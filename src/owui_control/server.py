"""MCP server exposing OpenWebUI function/pipeline management as tools.

Run modes:
  - stdio (default): `owui-control-mcp` or `python -m owui_control.server`
  - streamable-http: `owui-control-mcp --transport http --host 0.0.0.0 --port 7700`

All tools talk to OpenWebUI via OWUI_BASE_URL + OWUI_ADMIN_API_KEY.
"""

from __future__ import annotations

import argparse
import ast
import json
import logging
import os
import re
from pathlib import Path
from typing import Any, Optional

import httpx
from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings

from .client import OWUIClient

log = logging.getLogger("owui_control")
logging.basicConfig(
    level=os.environ.get("LOG_LEVEL", "INFO"),
    format="%(asctime)s %(levelname)s %(name)s | %(message)s",
)


mcp = FastMCP(
    name="owui-control",
    instructions=(
        "Tools for inspecting and modifying OpenWebUI functions/pipelines (filter, pipe, action). "
        "Use list_pipelines first to discover ids, then get_pipeline to read source/valves, "
        "then upsert_pipeline to install or replace one. Use export_pipelines to back everything up to disk. "
        "Use update_valves to change a pipeline's runtime configuration without touching its code."
    ),
    transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False),
)


def _client() -> OWUIClient:
    return OWUIClient()


def _summarize(fn: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": fn.get("id"),
        "name": fn.get("name"),
        "type": fn.get("type"),
        "is_active": fn.get("is_active", False),
        "is_global": fn.get("is_global", False),
        "updated_at": fn.get("updated_at"),
        "created_at": fn.get("created_at"),
    }


FORBIDDEN_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("os-system", re.compile(r"\bos\.system\s*\(")),
    ("subprocess-shell", re.compile(r"subprocess\.[A-Za-z_]+\([^)]*shell\s*=\s*True")),
    ("eval-call", re.compile(r"\beval\s*\(")),
    ("exec-call", re.compile(r"\bexec\s*\(")),
    ("dunder-import", re.compile(r"\b__import__\s*\(")),
    ("rm-rf-root", re.compile(r"rm\s+-rf\s+/(?!\w)")),
]


def _validate_content(content: str, expected_class: Optional[str] = None) -> dict[str, Any]:
    """Static check for OpenWebUI pipeline source.

    1. AST parses cleanly.
    2. Defines at least one of: Pipe, Filter, Action, Pipeline.
    3. (optional) defines `expected_class` exactly.
    4. Does not contain any FORBIDDEN_PATTERNS.
    """
    errors: list[str] = []
    warnings: list[str] = []
    classes: list[str] = []

    try:
        tree = ast.parse(content)
    except SyntaxError as e:
        return {
            "ok": False,
            "errors": [f"SyntaxError: {e.msg} at line {e.lineno} col {e.offset}"],
            "warnings": [],
            "classes": [],
        }

    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef):
            classes.append(node.name)

    allowed = {"Pipe", "Filter", "Action", "Pipeline"}
    if not (allowed & set(classes)):
        errors.append(
            f"missing required class - expected one of {sorted(allowed)}, found {classes or '[]'}"
        )

    if expected_class and expected_class not in classes:
        errors.append(f"expected class {expected_class!r} not defined; found {classes}")

    for name, pat in FORBIDDEN_PATTERNS:
        if pat.search(content):
            errors.append(f"forbidden pattern: {name}")

    if "Filter" in classes:
        if "def inlet" not in content:
            warnings.append("Filter class should define inlet()")
        if "def outlet" not in content:
            warnings.append("Filter class should define outlet()")
    if "Pipe" in classes and "def pipe" not in content:
        warnings.append("Pipe class should define pipe()")

    return {
        "ok": not errors,
        "errors": errors,
        "warnings": warnings,
        "classes": sorted(set(classes)),
    }


@mcp.tool()
async def validate_pipeline_content(
    content: str, expected_class: Optional[str] = None
) -> dict[str, Any]:
    """Validate a pipeline's Python source WITHOUT installing it. Returns ok/errors/warnings/classes.

    Use this before upsert_pipeline as a static gate. Checks for syntax errors, required class
    presence (Pipe/Filter/Action/Pipeline), and forbidden patterns (eval, exec, os.system,
    subprocess shell=True, etc.).
    """
    return _validate_content(content, expected_class)


@mcp.tool()
async def list_pipelines() -> dict[str, Any]:
    """List all installed OpenWebUI functions (pipelines, filters, actions).

    Returns a compact summary - id, name, type, active/global flags, timestamps.
    Use get_pipeline(id) for full source + valves of a single one.
    """
    async with _client() as c:
        rows = await c.list_functions()
    return {"count": len(rows), "items": [_summarize(r) for r in rows]}


@mcp.tool()
async def get_pipeline(id: str) -> dict[str, Any]:
    """Fetch full details for one function: id, name, type, content (Python source), meta, valves."""
    async with _client() as c:
        fn = await c.get_function(id)
        try:
            valves = await c.get_valves(id)
        except httpx.HTTPStatusError:
            valves = {}
        try:
            valves_spec = await c.get_valves_spec(id)
        except httpx.HTTPStatusError:
            valves_spec = {}
    fn["valves"] = valves
    fn["valves_spec"] = valves_spec
    return fn


@mcp.tool()
async def upsert_pipeline(
    id: str,
    name: str,
    content: str,
    description: Optional[str] = None,
) -> dict[str, Any]:
    """Create or replace an OpenWebUI function.

    `id` must match the function id (alphanumeric/underscore). `content` is the full Python
    source (must define `class Pipe`, `class Filter`, or `class Action` with the right shape -
    OpenWebUI parses this on insert). After this returns, the function is live; OWUI does NOT
    require a process restart for filter/pipe/action functions.
    """
    meta = {"description": description or "", "manifest": {}}
    async with _client() as c:
        result = await c.upsert_function(id, name=name, content=content, meta=meta)
    return _summarize(result)


@mcp.tool()
async def update_valves(id: str, valves: dict[str, Any]) -> dict[str, Any]:
    """Replace a function's `Valves` (runtime config). `valves` is a flat key/value map.
    Use get_pipeline(id) first to see the current valves and valves_spec."""
    async with _client() as c:
        return await c.update_valves(id, valves)


@mcp.tool()
async def toggle_pipeline(id: str) -> dict[str, Any]:
    """Toggle a function's is_active flag (on <-> off)."""
    async with _client() as c:
        result = await c.toggle_function(id)
    return _summarize(result)


@mcp.tool()
async def toggle_pipeline_global(id: str) -> dict[str, Any]:
    """Toggle a filter function's is_global flag (applies to all chats <-> opt-in only)."""
    async with _client() as c:
        result = await c.toggle_global(id)
    return _summarize(result)


@mcp.tool()
async def delete_pipeline(id: str) -> dict[str, Any]:
    """PERMANENTLY delete a function from OpenWebUI. Use with caution.
    Run export_pipelines first to back up if you might want it back."""
    async with _client() as c:
        ok = await c.delete_function(id)
    return {"deleted": ok, "id": id}


@mcp.tool()
async def export_pipelines(
    output_dir: str = "/data/exports",
    write_to_disk: bool = True,
) -> dict[str, Any]:
    """Export every OpenWebUI function (with valves) as `.py` files plus a manifest.

    Writes one file per function: `{output_dir}/{id}.py` and `{output_dir}/{id}.valves.json`,
    plus `manifest.json` listing all rows. If write_to_disk=False, returns the dump in memory only.
    """
    async with _client() as c:
        rows = await c.export_all()

    summaries = [_summarize(r) for r in rows]
    if not write_to_disk:
        return {"count": len(rows), "items": summaries, "wrote": False}

    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)
    written: list[str] = []
    for r in rows:
        fid = r.get("id")
        if not fid:
            continue
        py_path = out / f"{fid}.py"
        py_path.write_text(r.get("content", ""))
        written.append(str(py_path))
        valves = r.get("valves")
        if valves is not None:
            (out / f"{fid}.valves.json").write_text(json.dumps(valves, indent=2, sort_keys=True))
    manifest_path = out / "manifest.json"
    manifest_path.write_text(
        json.dumps(
            {
                "count": len(rows),
                "exported_at": __import__("datetime").datetime.utcnow().isoformat() + "Z",
                "items": summaries,
            },
            indent=2,
            sort_keys=True,
        )
    )
    return {
        "count": len(rows),
        "items": summaries,
        "wrote": True,
        "output_dir": str(out),
        "files": written,
        "manifest": str(manifest_path),
    }


def _build_starlette_app() -> Any:
    """Build a Starlette ASGI app that serves the MCP server over streamable HTTP.

    A Bearer-token auth middleware is wrapped around the MCP routes so that mcpo (and
    the parent agent) can authenticate against this server.
    """
    from starlette.applications import Starlette
    from starlette.middleware import Middleware
    from starlette.middleware.base import BaseHTTPMiddleware
    from starlette.responses import JSONResponse
    from starlette.routing import Mount, Route

    expected_token = os.environ.get("OWUI_CONTROL_AUTH_TOKEN", "")

    class BearerAuth(BaseHTTPMiddleware):
        async def dispatch(self, request, call_next):
            if request.url.path in ("/health", "/healthz"):
                return await call_next(request)
            if not expected_token:
                return await call_next(request)
            header = request.headers.get("authorization", "")
            if not header.startswith("Bearer "):
                return JSONResponse({"detail": "missing bearer"}, status_code=401)
            if header.split(" ", 1)[1].strip() != expected_token:
                return JSONResponse({"detail": "invalid bearer"}, status_code=401)
            return await call_next(request)

    async def health(_request):
        return JSONResponse(
            {
                "status": "ok",
                "service": "owui-control-mcp",
                "owui_base_url": os.environ.get("OWUI_BASE_URL", "http://open-webui:8080"),
                "auth_required": bool(expected_token),
            }
        )

    streamable_app = mcp.streamable_http_app()
    return Starlette(
        debug=False,
        routes=[
            Route("/health", health),
            Route("/healthz", health),
            Mount("/", app=streamable_app),
        ],
        middleware=[Middleware(BearerAuth)],
        lifespan=streamable_app.router.lifespan_context,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="owui-control MCP server")
    parser.add_argument("--transport", choices=["stdio", "http"], default=os.environ.get("MCP_TRANSPORT", "stdio"))
    parser.add_argument("--host", default=os.environ.get("HOST", "0.0.0.0"))
    parser.add_argument("--port", type=int, default=int(os.environ.get("PORT", "7700")))
    args = parser.parse_args()

    if args.transport == "stdio":
        mcp.run(transport="stdio")
        return

    import uvicorn

    app = _build_starlette_app()
    log.info(
        "starting owui-control-mcp on %s:%d (auth=%s, owui=%s)",
        args.host,
        args.port,
        "on" if os.environ.get("OWUI_CONTROL_AUTH_TOKEN") else "off",
        os.environ.get("OWUI_BASE_URL", "http://open-webui:8080"),
    )
    uvicorn.run(app, host=args.host, port=args.port, log_level="info")


if __name__ == "__main__":
    main()

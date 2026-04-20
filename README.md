# owui-control-mcp

MCP server that exposes OpenWebUI function/pipeline management as tools so other agents
(Claude Code via stdio MCP, OpenWebUI itself via mcpo, etc.) can list, install, modify,
toggle, and back up pipelines without manual sqlite surgery.

## Tools

9 tools total. `validate_pipeline_content` is intentionally the first entry because
it's the static gate that precedes an install (and the one X4 calls before ever
touching OWUI — see [`docs/deploy-pipeline.md`](../docs/deploy-pipeline.md)).

| Tool | Purpose |
| --- | --- |
| `validate_pipeline_content(content, expected_class?)` | Static validation of Python source WITHOUT installing it: AST parse, required `class Pipe \| Filter \| Action \| Pipeline`, forbidden patterns (`eval`, `exec`, `os.system`, `subprocess(..., shell=True)`, etc). Returns `{ok, errors[], warnings[], classes[]}`. |
| `list_pipelines()` | Compact inventory of every installed function (filter / pipe / action). |
| `get_pipeline(id)` | Full row for one function: source code, valves, valves spec, meta. |
| `upsert_pipeline(id, name, content, description?)` | Create or replace a function. |
| `update_valves(id, valves)` | Replace runtime configuration. |
| `toggle_pipeline(id)` | Toggle `is_active`. |
| `toggle_pipeline_global(id)` | Toggle `is_global` (filter-only). |
| `delete_pipeline(id)` | Permanently delete. |
| `export_pipelines(output_dir, write_to_disk)` | Snapshot all functions as `.py` + `.valves.json`. |

## Configuration

Required environment variables:

| Var | Default | Description |
| --- | --- | --- |
| `OWUI_BASE_URL` | `http://open-webui:8080` | OpenWebUI internal URL. |
| `OWUI_ADMIN_API_KEY` | (none) | Admin Bearer token (the `sk-...` from OWUI Settings → Account → API Keys). |
| `OWUI_CONTROL_AUTH_TOKEN` | (none) | Bearer token clients must present to call this server. Skip auth in stdio mode. |
| `MCP_TRANSPORT` | `stdio` | `stdio` or `http`. |
| `PORT` | `7700` | Port for `http` transport. |

## Running

### Local (uv)

```bash
uv venv
uv sync
OWUI_BASE_URL=http://localhost:3000 OWUI_ADMIN_API_KEY=sk-... uv run owui-control-mcp --transport http --port 7700
```

### Docker

Built and orchestrated by `/root/stack/docker-compose.yml` as the `owui-control-mcp`
service. Talks to `open-webui` on the `stack_default` network.

### Staging sidecar (L4)

A second instance runs alongside the prod one, pointed at a staging OpenWebUI:

| Service | Points at | Host bind |
| --- | --- | --- |
| `owui-control-mcp` (prod) | `http://open-webui:8080` | `127.0.0.1:7700` |
| `owui-control-mcp-staging` (L4) | `http://open-webui-staging:8080` | `127.0.0.1:7701` |

Both expose the same 9 tools. `mcpo` routes them separately as `owui_control/*` and
`owui_control_staging/*`. The X4 Deploy Pipeline workflow installs into the staging
route first, verifies the function is retrievable, and only then promotes to prod
(see [`docs/deploy-pipeline.md`](../docs/deploy-pipeline.md)). Staging is
loopback-only; Caddy does NOT route to it.

## Verifying

```bash
curl http://localhost:7700/health
curl -X POST http://localhost:7700/mcp \
  -H "Authorization: Bearer ${OWUI_CONTROL_AUTH_TOKEN}" \
  -H 'Content-Type: application/json' \
  -d '{"jsonrpc":"2.0","id":1,"method":"tools/list"}'
```

"""Thin async HTTP client for the OpenWebUI Functions API."""

from __future__ import annotations

import os
from typing import Any, Optional

import httpx


class OWUIClient:
    """Async client wrapping `/api/v1/functions/...` endpoints.

    All admin endpoints require a Bearer JWT or admin API key.
    """

    def __init__(
        self,
        base_url: Optional[str] = None,
        api_key: Optional[str] = None,
        timeout: float = 30.0,
    ) -> None:
        self.base_url = (base_url or os.environ.get("OWUI_BASE_URL", "http://open-webui:8080")).rstrip("/")
        key = api_key or os.environ.get("OWUI_ADMIN_API_KEY", "")
        if not key:
            raise RuntimeError("OWUI_ADMIN_API_KEY must be set (or pass api_key=...)")
        self._client = httpx.AsyncClient(
            base_url=self.base_url,
            headers={
                "Authorization": f"Bearer {key}",
                "Content-Type": "application/json",
            },
            timeout=timeout,
        )

    async def aclose(self) -> None:
        await self._client.aclose()

    async def __aenter__(self) -> "OWUIClient":
        return self

    async def __aexit__(self, *_exc: Any) -> None:
        await self.aclose()

    async def list_functions(self) -> list[dict[str, Any]]:
        r = await self._client.get("/api/v1/functions/")
        r.raise_for_status()
        return r.json()

    async def get_function(self, function_id: str) -> dict[str, Any]:
        r = await self._client.get(f"/api/v1/functions/id/{function_id}")
        r.raise_for_status()
        return r.json()

    async def get_valves(self, function_id: str) -> dict[str, Any]:
        r = await self._client.get(f"/api/v1/functions/id/{function_id}/valves")
        r.raise_for_status()
        return r.json() or {}

    async def get_valves_spec(self, function_id: str) -> dict[str, Any]:
        r = await self._client.get(f"/api/v1/functions/id/{function_id}/valves/spec")
        r.raise_for_status()
        return r.json() or {}

    async def update_valves(self, function_id: str, valves: dict[str, Any]) -> dict[str, Any]:
        r = await self._client.post(
            f"/api/v1/functions/id/{function_id}/valves/update",
            json=valves,
        )
        r.raise_for_status()
        return r.json() or {}

    async def create_function(
        self,
        function_id: str,
        name: str,
        content: str,
        meta: Optional[dict[str, Any]] = None,
    ) -> dict[str, Any]:
        payload = {
            "id": function_id,
            "name": name,
            "content": content,
            "meta": meta or {"description": "", "manifest": {}},
        }
        r = await self._client.post("/api/v1/functions/create", json=payload)
        r.raise_for_status()
        return r.json()

    async def update_function(
        self,
        function_id: str,
        name: Optional[str] = None,
        content: Optional[str] = None,
        meta: Optional[dict[str, Any]] = None,
    ) -> dict[str, Any]:
        existing = await self.get_function(function_id)
        payload = {
            "id": function_id,
            "name": name if name is not None else existing.get("name", function_id),
            "content": content if content is not None else existing.get("content", ""),
            "meta": meta if meta is not None else existing.get("meta") or {"description": "", "manifest": {}},
        }
        r = await self._client.post(
            f"/api/v1/functions/id/{function_id}/update",
            json=payload,
        )
        r.raise_for_status()
        return r.json()

    async def upsert_function(
        self,
        function_id: str,
        name: str,
        content: str,
        meta: Optional[dict[str, Any]] = None,
    ) -> dict[str, Any]:
        try:
            await self.get_function(function_id)
        except httpx.HTTPStatusError as e:
            if e.response.status_code in (401, 404):
                return await self.create_function(function_id, name, content, meta)
            raise
        return await self.update_function(function_id, name=name, content=content, meta=meta)

    async def toggle_function(self, function_id: str) -> dict[str, Any]:
        r = await self._client.post(f"/api/v1/functions/id/{function_id}/toggle")
        r.raise_for_status()
        return r.json()

    async def toggle_global(self, function_id: str) -> dict[str, Any]:
        r = await self._client.post(f"/api/v1/functions/id/{function_id}/toggle/global")
        r.raise_for_status()
        return r.json()

    async def delete_function(self, function_id: str) -> bool:
        r = await self._client.delete(f"/api/v1/functions/id/{function_id}/delete")
        r.raise_for_status()
        return bool(r.json())

    async def export_all(self) -> list[dict[str, Any]]:
        r = await self._client.get("/api/v1/functions/export")
        r.raise_for_status()
        return r.json()

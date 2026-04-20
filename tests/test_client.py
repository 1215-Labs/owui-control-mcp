"""Unit tests for owui_control.client.OWUIClient (HTTP layer mocked)."""

from __future__ import annotations

import os
import re

import httpx
import pytest
import respx

from owui_control.client import OWUIClient


@pytest.fixture(autouse=True)
def _env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OWUI_BASE_URL", "http://test-owui:8080")
    monkeypatch.setenv("OWUI_ADMIN_API_KEY", "sk-test")


@pytest.mark.asyncio
async def test_init_requires_api_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("OWUI_ADMIN_API_KEY", raising=False)
    with pytest.raises(RuntimeError, match="OWUI_ADMIN_API_KEY"):
        OWUIClient()


@pytest.mark.asyncio
@respx.mock
async def test_list_functions() -> None:
    respx.get("http://test-owui:8080/api/v1/functions/").mock(
        return_value=httpx.Response(200, json=[{"id": "f1"}, {"id": "f2"}])
    )
    async with OWUIClient() as c:
        rows = await c.list_functions()
    assert len(rows) == 2 and rows[0]["id"] == "f1"


@pytest.mark.asyncio
@respx.mock
async def test_get_function() -> None:
    respx.get("http://test-owui:8080/api/v1/functions/id/foo").mock(
        return_value=httpx.Response(200, json={"id": "foo", "name": "Foo"})
    )
    async with OWUIClient() as c:
        fn = await c.get_function("foo")
    assert fn["id"] == "foo"


@pytest.mark.asyncio
@respx.mock
async def test_upsert_create_path() -> None:
    respx.get("http://test-owui:8080/api/v1/functions/id/newfn").mock(
        return_value=httpx.Response(404, json={"detail": "not found"})
    )
    create_route = respx.post("http://test-owui:8080/api/v1/functions/create").mock(
        return_value=httpx.Response(200, json={"id": "newfn", "name": "n"})
    )
    async with OWUIClient() as c:
        result = await c.upsert_function("newfn", name="n", content="class Pipe: pass")
    assert create_route.called
    assert result["id"] == "newfn"


@pytest.mark.asyncio
@respx.mock
async def test_upsert_update_path() -> None:
    respx.get("http://test-owui:8080/api/v1/functions/id/oldfn").mock(
        return_value=httpx.Response(
            200,
            json={"id": "oldfn", "name": "old", "content": "x", "meta": {"description": "d"}},
        )
    )
    update_route = respx.post(re.compile(r".*/api/v1/functions/id/oldfn/update$")).mock(
        return_value=httpx.Response(200, json={"id": "oldfn", "name": "n"})
    )
    async with OWUIClient() as c:
        result = await c.upsert_function("oldfn", name="n", content="class Pipe: pass")
    assert update_route.called
    assert result["id"] == "oldfn"


@pytest.mark.asyncio
@respx.mock
async def test_toggle_pipeline() -> None:
    respx.post(re.compile(r".*/api/v1/functions/id/foo/toggle$")).mock(
        return_value=httpx.Response(200, json={"id": "foo", "is_active": True})
    )
    async with OWUIClient() as c:
        out = await c.toggle_function("foo")
    assert out["is_active"] is True


@pytest.mark.asyncio
@respx.mock
async def test_export_all() -> None:
    respx.get("http://test-owui:8080/api/v1/functions/export").mock(
        return_value=httpx.Response(
            200,
            json=[
                {"id": "a", "content": "code-a", "valves": {"k": "v"}},
                {"id": "b", "content": "code-b"},
            ],
        )
    )
    async with OWUIClient() as c:
        rows = await c.export_all()
    assert {r["id"] for r in rows} == {"a", "b"}


@pytest.mark.asyncio
@respx.mock
async def test_delete_function() -> None:
    respx.delete(re.compile(r".*/api/v1/functions/id/foo/delete$")).mock(
        return_value=httpx.Response(200, json=True)
    )
    async with OWUIClient() as c:
        ok = await c.delete_function("foo")
    assert ok is True


@pytest.mark.asyncio
@respx.mock
async def test_update_valves() -> None:
    respx.post(re.compile(r".*/api/v1/functions/id/foo/valves/update$")).mock(
        return_value=httpx.Response(200, json={"k": "newv"})
    )
    async with OWUIClient() as c:
        out = await c.update_valves("foo", {"k": "newv"})
    assert out == {"k": "newv"}


def test_base_url_strip_trailing_slash(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OWUI_BASE_URL", "http://x.test/")
    c = OWUIClient()
    assert c.base_url == "http://x.test"


def test_env_takes_precedence_over_default() -> None:
    c = OWUIClient()
    assert c.base_url == "http://test-owui:8080"
    assert os.environ.get("OWUI_ADMIN_API_KEY") == "sk-test"

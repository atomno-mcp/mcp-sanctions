"""Серверный слой: hosted wrappers, tool paths, client singleton, CLI parser."""

from __future__ import annotations

from dataclasses import replace

import pytest

import mcp_sanctions.server as srv
from mcp_sanctions.errors import BackendError, SanctionsError


async def test_no_token_hint(monkeypatch) -> None:
    monkeypatch.setattr(srv, "_settings", replace(srv._settings, token=None))
    out = await srv._hosted_call("screen_person", lambda: _fail())
    assert out["error"] == "missing_token"
    assert "MCP_SANCTIONS_API_KEY" in out["message_ru"]
    assert out["disclaimer"] == srv.DISCLAIMER


async def test_disclaimer_injected(monkeypatch) -> None:
    monkeypatch.setattr(srv, "_settings", replace(srv._settings, token="k"))

    async def _ok() -> dict:
        return {"matched": False}

    out = await srv._hosted_call("screen_inn", _ok)
    assert out["disclaimer"] == srv.DISCLAIMER


async def test_hosted_backend_error_500(monkeypatch) -> None:
    monkeypatch.setattr(srv, "_settings", replace(srv._settings, token="k"))

    async def _boom() -> dict:
        raise BackendError(500, "down")

    out = await srv._hosted_call("screen_person", _boom)
    assert out["error"] == "backend_error"
    assert out["status"] == 500


async def test_hosted_backend_error_401(monkeypatch) -> None:
    monkeypatch.setattr(srv, "_settings", replace(srv._settings, token="k"))

    async def _boom() -> dict:
        raise BackendError(401, "bad key")

    out = await srv._hosted_call("screen_inn", _boom)
    assert out["error"] == "missing_token"


async def test_hosted_sanctions_error(monkeypatch) -> None:
    monkeypatch.setattr(srv, "_settings", replace(srv._settings, token="k"))

    async def _boom() -> dict:
        raise SanctionsError("offline")

    out = await srv._hosted_call("list_watchlists", _boom)
    assert out["error"] == "unavailable"


@pytest.fixture
def with_token_and_mock_call(monkeypatch):
    monkeypatch.setattr(srv, "_settings", replace(srv._settings, token="k"))

    async def _mock_call(fn):
        return {"matched": False, "source": "ofac"}

    monkeypatch.setattr(srv, "_call", _mock_call)


async def test_screen_person_tool(with_token_and_mock_call) -> None:
    out = await srv.screen_person("Иванов Иван Иванович", "1980-01-01")
    assert out["disclaimer"] == srv.DISCLAIMER
    assert out["source"] == "ofac"


async def test_screen_entity_tool(with_token_and_mock_call) -> None:
    out = await srv.screen_entity("ООО Ромашка", "7707083893", None)
    assert out["disclaimer"] == srv.DISCLAIMER


async def test_screen_inn_tool(with_token_and_mock_call) -> None:
    out = await srv.screen_inn("7707083893")
    assert out["disclaimer"] == srv.DISCLAIMER


async def test_list_watchlists_tool(with_token_and_mock_call) -> None:
    out = await srv.list_watchlists()
    assert out["disclaimer"] == srv.DISCLAIMER


async def test_screen_foreign_agent_tool(with_token_and_mock_call) -> None:
    out = await srv.screen_foreign_agent("Новикова Мария Ивановна", None)
    assert out["disclaimer"] == srv.DISCLAIMER


async def test_get_client_singleton(monkeypatch) -> None:
    monkeypatch.setattr(srv, "_client", None)
    monkeypatch.setattr(srv, "_settings", replace(srv._settings, token="k", api_base="http://test"))

    class FakeClient:
        async def aclose(self) -> None:
            return None

    monkeypatch.setattr(srv, "SanctionsClient", lambda _s: FakeClient())
    first = await srv._get_client()
    second = await srv._get_client()
    assert first is second


def test_build_arg_parser_version() -> None:
    parser = srv._build_arg_parser()
    with pytest.raises(SystemExit):
        parser.parse_args(["--version"])


async def _fail() -> dict:
    raise AssertionError("should not be called without token")

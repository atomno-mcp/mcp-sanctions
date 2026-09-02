"""HTTP-клиент к hosted-бэкенду: happy path, 4xx/5xx, таймаут (respx-моки)."""

from __future__ import annotations

import httpx
import pytest
import respx

from mcp_sanctions.client import SanctionsClient
from mcp_sanctions.config import Settings
from mcp_sanctions.errors import BackendError, BackendUnavailable

BASE = "http://test/sanctions"


def _client() -> SanctionsClient:
    return SanctionsClient(Settings(api_base=BASE, token="k", timeout=5.0))


@respx.mock
async def test_screen_person_happy_path() -> None:
    respx.post(f"{BASE}/v1/screen/person").mock(
        return_value=httpx.Response(
            200,
            json={
                "matched": False,
                "message_ru": "На дату 2026-07-07 совпадений в поддерживаемых перечнях (5) не обнаружено",
                "lists_versions": [],
            },
        )
    )
    c = _client()
    try:
        out = await c.screen_person("Иванов Иван Иванович", "1980-01-01")
        assert out["matched"] is False
        assert "перечнях" in out["message_ru"]
    finally:
        await c.aclose()


@respx.mock
async def test_screen_inn_sends_payload() -> None:
    route = respx.post(f"{BASE}/v1/screen/inn").mock(
        return_value=httpx.Response(200, json={"matched": False, "inn": "7701234567"})
    )
    c = _client()
    try:
        out = await c.screen_inn("7701234567")
        assert out["inn"] == "7701234567"
        assert b"7701234567" in route.calls.last.request.read()
    finally:
        await c.aclose()


@respx.mock
async def test_list_watchlists_get() -> None:
    respx.get(f"{BASE}/v1/watchlists").mock(
        return_value=httpx.Response(200, json={"watchlists": [{"id": "rosfinmonitoring"}]})
    )
    c = _client()
    try:
        out = await c.list_watchlists()
        assert out["watchlists"][0]["id"] == "rosfinmonitoring"
    finally:
        await c.aclose()


@respx.mock
async def test_screen_foreign_agent_post() -> None:
    route = respx.post(f"{BASE}/v1/screen/foreign-agent").mock(
        return_value=httpx.Response(200, json={"match_found": False, "fio": "Test"})
    )
    c = _client()
    try:
        out = await c.screen_foreign_agent("Test Person", "123456789012")
        assert out["match_found"] is False
        assert b"Test Person" in route.calls.last.request.read()
    finally:
        await c.aclose()


@respx.mock
async def test_backend_401() -> None:
    respx.post(f"{BASE}/v1/screen/entity").mock(
        return_value=httpx.Response(401, json={"error": "unauthorized"})
    )
    c = _client()
    try:
        with pytest.raises(BackendError) as ei:
            await c.screen_entity("ООО Ромашка", "7701234567", None)
        assert ei.value.status_code == 401
    finally:
        await c.aclose()


@respx.mock
async def test_timeout() -> None:
    respx.post(f"{BASE}/v1/screen/person").mock(side_effect=httpx.TimeoutException("slow"))
    c = _client()
    try:
        with pytest.raises(BackendUnavailable):
            await c.screen_person("Test User", None)
    finally:
        await c.aclose()

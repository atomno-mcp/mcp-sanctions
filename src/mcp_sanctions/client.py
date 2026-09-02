"""HTTP-клиент к hosted-бэкенду sanctions (api.atomno-mcp.ru/sanctions).

Тонкая обёртка над httpx: один общий AsyncClient, заголовок X-API-Key, маппинг
ошибок в SanctionsError. Движок матчинга и ETL перечней — на приватном сервере.
ПДн запросов пользователей на нашей стороне не персистятся (LR-042).
"""

from __future__ import annotations

from typing import Any

import httpx

from . import __version__
from .config import Settings
from .errors import BackendError, BackendUnavailable

_USER_AGENT = f"atomno-mcp-sanctions/{__version__}"


class SanctionsClient:
    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        headers = {"User-Agent": _USER_AGENT, "Accept": "application/json"}
        if settings.token:
            headers["X-API-Key"] = settings.token
        self._client = httpx.AsyncClient(
            base_url=settings.api_base,
            timeout=settings.timeout,
            headers=headers,
        )

    async def aclose(self) -> None:
        await self._client.aclose()

    async def _post(self, path: str, payload: dict[str, Any]) -> dict[str, Any]:
        try:
            resp = await self._client.post(path, json=payload)
        except httpx.TimeoutException as exc:
            raise BackendUnavailable(f"timeout calling {path}") from exc
        except httpx.HTTPError as exc:
            raise BackendUnavailable(f"network error calling {path}: {exc}") from exc
        return self._parse(resp)

    async def _get(self, path: str) -> dict[str, Any]:
        try:
            resp = await self._client.get(path)
        except httpx.TimeoutException as exc:
            raise BackendUnavailable(f"timeout calling {path}") from exc
        except httpx.HTTPError as exc:
            raise BackendUnavailable(f"network error calling {path}: {exc}") from exc
        return self._parse(resp)

    @staticmethod
    def _parse(resp: httpx.Response) -> dict[str, Any]:
        if resp.status_code >= 400:
            raise BackendError(resp.status_code, _extract_detail(resp))
        try:
            return resp.json()
        except ValueError as exc:
            raise BackendError(resp.status_code, "invalid JSON in response") from exc

    async def screen_person(self, full_name: str, birth_date: str | None) -> dict[str, Any]:
        return await self._post(
            "/v1/screen/person",
            {"full_name": full_name, "birth_date": birth_date},
        )

    async def screen_entity(
        self,
        name: str,
        inn: str | None,
        ogrn: str | None,
    ) -> dict[str, Any]:
        return await self._post(
            "/v1/screen/entity",
            {"name": name, "inn": inn, "ogrn": ogrn},
        )

    async def screen_inn(self, inn: str) -> dict[str, Any]:
        return await self._post("/v1/screen/inn", {"inn": inn})

    async def list_watchlists(self) -> dict[str, Any]:
        return await self._get("/v1/watchlists")

    async def screen_foreign_agent(self, fio: str, inn: str | None) -> dict[str, Any]:
        return await self._post(
            "/v1/screen/foreign-agent",
            {"fio": fio, "inn": inn},
        )


def _extract_detail(resp: httpx.Response) -> str:
    try:
        body = resp.json()
    except ValueError:
        return resp.text[:300] or resp.reason_phrase
    if isinstance(body, dict):
        for key in ("message_ru", "detail", "message", "error"):
            if body.get(key):
                return str(body[key])
    return str(body)[:300]

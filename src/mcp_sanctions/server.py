"""FastMCP entrypoint для atomno-mcp-sanctions (тонкий клиент).

Все тулы проксируют к hosted-бэкенду Atomno Labs (тариф Pro, ключ
MCP_SANCTIONS_API_KEY): screen_person, screen_entity, screen_inn,
list_watchlists. Каждый ответ несёт disclaimer. Инструмент не выносит
суждений о лице — только нейтральные совпадения с публичными перечнями
(см. spec LR-002, LR-030). Список отказников ЦБ не поддерживается (LR-001).
"""

from __future__ import annotations

import argparse
import asyncio
import atexit
import logging
import os
from typing import Annotated, Any

from fastmcp import FastMCP
from pydantic import Field

from . import __version__
from .client import SanctionsClient
from .config import Settings
from .errors import BackendError, SanctionsError
from .person_notice import (
    FOREIGN_AGENT_REGISTRY_RU,
    FOREIGN_AGENT_URL,
    SCREEN_PERSON_REGISTRY_RU,
    SCREEN_PERSON_URL,
    attach_person_notice,
)

logger = logging.getLogger("mcp_sanctions")

_SUPPORTED_TRANSPORTS = ("stdio", "http", "sse", "streamable-http")
_DEFAULT_TRANSPORT = "stdio"
_DEFAULT_HTTP_HOST = "127.0.0.1"
_DEFAULT_HTTP_PORT = 8000
_VALID_LOG_LEVELS = ("DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL")

DISCLAIMER = (
    "Инструмент не выносит суждений о лице и не является основанием для "
    "каких-либо решений сам по себе. Результат — только совпадение с публичным "
    "перечнем на указанную дату; данные могут устаревать. Проверяйте "
    "первоисточник. Ответственность за принимаемые решения несёт пользователь."
)

mcp: FastMCP = FastMCP(
    name="atomno-mcp-sanctions",
    instructions=(
        "Sanctions and watchlist screening for AI agents (KYC/AML compliance): "
        "screen a person by full name (optional birth date), screen an organization "
        "by name/INN/OGRN, quick INN lookup, and list supported public watchlists "
        "(Rosfinmonitoring, OFAC SDN, EU consolidated, UK OFSI, UN Security Council). "
        "Neutral output only — match level exact/partial/possible_namesake, no labels "
        "like 'terrorist' or 'fraudster'. Central Bank refusal list is NOT supported "
        "(not public). All tools need a Pro key (MCP_SANCTIONS_API_KEY) via the "
        "Atomno Labs hosted API. Every answer carries a disclaimer; manual "
        "verification is required. Get a key at "
        "https://atomno-mcp.ru/pricing#sanctions-pro."
    ),
)

_client: SanctionsClient | None = None
_client_lock = asyncio.Lock()
_settings = Settings.from_env()


async def _get_client() -> SanctionsClient:
    global _client
    if _client is not None:
        return _client
    async with _client_lock:
        if _client is None:
            _client = SanctionsClient(_settings)
            atexit.register(_close_client_atexit)
    assert _client is not None
    return _client


def _close_client_atexit() -> None:
    if _client is None:
        return
    try:
        asyncio.run(_client.aclose())
    except RuntimeError:
        pass


def _no_token_hint() -> dict[str, Any]:
    return {
        "error": "missing_token",
        "message_ru": (
            "Не задан MCP_SANCTIONS_API_KEY. Скрининг по санкционным перечням — "
            "платный (тариф Pro). Ключ: https://atomno-mcp.ru/pricing#sanctions-pro"
        ),
        "disclaimer": DISCLAIMER,
    }


async def _hosted_call(name: str, coro_factory) -> dict[str, Any]:
    if not _settings.has_token:
        return _no_token_hint()
    try:
        result = await coro_factory()
        result.setdefault("disclaimer", DISCLAIMER)
        return result
    except BackendError as exc:
        if exc.status_code == 401:
            return _no_token_hint()
        logger.warning("%s backend %s: %s", name, exc.status_code, exc.detail)
        return {
            "error": "backend_error",
            "status": exc.status_code,
            "message": exc.detail,
            "disclaimer": DISCLAIMER,
        }
    except SanctionsError as exc:
        logger.warning("%s failed: %s", name, exc)
        return {"error": "unavailable", "message": str(exc), "disclaimer": DISCLAIMER}


async def _call(fn) -> dict[str, Any]:
    client = await _get_client()
    return await fn(client)


@mcp.tool
async def screen_person(
    full_name: Annotated[
        str,
        Field(min_length=1, description="ФИО физлица для скрининга (напр. «Иванов Иван Иванович»)."),
    ],
    birth_date: Annotated[
        str | None,
        Field(default=None, description="Дата рождения YYYY-MM-DD для дизамбигуации однофамильцев."),
    ] = None,
) -> dict[str, Any]:
    """Скрининг физлица по ФИО (+ опционально дата рождения) по публичным перечням. Нейтральная выдача, требуется ручная верификация. Тариф Pro."""
    result = await _hosted_call(
        "screen_person",
        lambda: _call(lambda c: c.screen_person(full_name, birth_date)),
    )
    return attach_person_notice(
        result,
        source_registry_ru=SCREEN_PERSON_REGISTRY_RU,
        source_url=SCREEN_PERSON_URL,
    )


@mcp.tool
async def screen_entity(
    name: Annotated[
        str,
        Field(min_length=1, description=(
            "Полное название организации, подходящее для сверки с названием из "
            "перечня."
        )),
    ],
    inn: Annotated[
        str | None,
        Field(default=None, description=(
            "Дополнительный идентификатор строкой из 10 или 12 цифр, если он "
            "известен."
        )),
    ] = None,
    ogrn: Annotated[
        str | None,
        Field(default=None, description=(
            "Дополнительный регистрационный номер строкой. ОГРН — 13 цифр, ОГРНИП — "
            "15."
        )),
    ] = None,
) -> dict[str, Any]:
    """Сверить название организации с публичными санкционными и контрольными перечнями.
    Передайте официальное название, добавьте ИНН или ОГРН, если они известны, чтобы
    различить организации с похожими названиями.

    Запрос на чтение требует действующий MCP_SANCTIONS_API_KEY и учитывается услугой. Ответ
    содержит совпадения и сведения об источниках. Перед выводом сверяйте идентификаторы,
    перечень и дату данных. Похожее название само по себе не подтверждает совпадение.
    Если известен только ИНН, используйте screen_inn.
    """
    return await _hosted_call(
        "screen_entity",
        lambda: _call(lambda c: c.screen_entity(name, inn, ogrn)),
    )


@mcp.tool
async def screen_inn(
    inn: Annotated[
        str,
        Field(min_length=10, max_length=12, description=(
            "ИНН строкой. Для ключа Кассы используйте ровно 10 цифр, без пробелов "
            "или разделителей."
        )),
    ],
) -> dict[str, Any]:
    """Проверить точное совпадение по ИНН в записях публичных перечней, содержащих этот
    идентификатор. Используйте, когда известен ИНН. Для поиска по названию и сверки
    похожих записей используйте screen_entity.

    Запрос на чтение требует действующий MCP_SANCTIONS_API_KEY и учитывается услугой. С
    ключом Кассы передавайте 10-значный ИНН организации. Пустая выдача означает
    отсутствие найденного точного совпадения в проверенных перечнях. Сверяйте даты и
    статусы источников, поскольку записи могут не содержать ИНН.
    """
    return await _hosted_call(
        "screen_inn",
        lambda: _call(lambda c: c.screen_inn(inn)),
    )


@mcp.tool
async def screen_foreign_agent(
    fio: Annotated[
        str,
        Field(min_length=1, description="ФИО или наименование для проверки по реестру иностранных агентов."),
    ],
    inn: Annotated[
        str | None,
        Field(default=None, description="ИНН (10 или 12 цифр), если известен."),
    ] = None,
) -> dict[str, Any]:
    """Проверка по реестру иностранных агентов (Минюст РФ): точное и нечёткое совпадение ФИО/ИНН. Нейтральная выдача."""
    result = await _hosted_call(
        "screen_foreign_agent",
        lambda: _call(lambda c: c.screen_foreign_agent(fio, inn)),
    )
    return attach_person_notice(
        result,
        source_registry_ru=FOREIGN_AGENT_REGISTRY_RU,
        source_url=FOREIGN_AGENT_URL,
    )


@mcp.tool
async def list_watchlists() -> dict[str, Any]:
    """Метаданные поддерживаемых публичных перечней: id, источник, версия, дата обновления. Тариф Pro."""
    return await _hosted_call(
        "list_watchlists",
        lambda: _call(lambda c: c.list_watchlists()),
    )


def _build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="atomno-mcp-sanctions",
        description=(
            "MCP server: sanctions/watchlist screening for persons and entities "
            "(Rosfinmonitoring, OFAC, EU, UK, UN). Neutral KYC/AML compliance tool."
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "Examples:\n"
            "  atomno-mcp-sanctions\n"
            "  atomno-mcp-sanctions --transport http --port 8000\n"
            "\n"
            "Environment:\n"
            "  MCP_SANCTIONS_API_KEY   — Pro API key for hosted backend.\n"
            "  MCP_SANCTIONS_LOG_LEVEL — logging level (overridden by --log-level).\n"
        ),
    )
    parser.add_argument(
        "--version",
        "-V",
        action="version",
        version=f"atomno-mcp-sanctions {__version__}",
        help="Show version and exit.",
    )
    parser.add_argument(
        "--transport",
        "-t",
        choices=_SUPPORTED_TRANSPORTS,
        default=_DEFAULT_TRANSPORT,
        help=f"MCP transport (default: {_DEFAULT_TRANSPORT}).",
    )
    parser.add_argument(
        "--host",
        default=_DEFAULT_HTTP_HOST,
        help=f"Host for http transports (default: {_DEFAULT_HTTP_HOST}).",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=_DEFAULT_HTTP_PORT,
        help=f"Port for http transports (default: {_DEFAULT_HTTP_PORT}).",
    )
    parser.add_argument(
        "--log-level",
        "-l",
        choices=_VALID_LOG_LEVELS,
        default=None,
        help="Logging level; overrides MCP_SANCTIONS_LOG_LEVEL (default: INFO).",
    )
    return parser


def _resolve_log_level(cli_value: str | None) -> str:
    if cli_value is not None:
        return cli_value
    env_raw = os.environ.get("MCP_SANCTIONS_LOG_LEVEL")
    if env_raw is None:
        return "INFO"
    env_norm = env_raw.strip().upper()
    if env_norm in _VALID_LOG_LEVELS:
        return env_norm
    raise ValueError(
        f"MCP_SANCTIONS_LOG_LEVEL={env_raw!r} is invalid. "
        f"Allowed: {', '.join(_VALID_LOG_LEVELS)}."
    )


def main(argv: list[str] | None = None) -> int:
    parser = _build_arg_parser()
    args = parser.parse_args(argv)
    try:
        log_level = _resolve_log_level(args.log_level)
    except ValueError as exc:
        parser.error(str(exc))
        return 2  # pragma: no cover

    logging.basicConfig(level=log_level)
    run_kwargs: dict[str, Any] = {"transport": args.transport}
    if args.transport in ("http", "sse", "streamable-http"):
        run_kwargs["host"] = args.host
        run_kwargs["port"] = args.port
    mcp.run(**run_kwargs)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

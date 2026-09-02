"""Обязательная тройка в ответах про человека: источник, дата, однофамилец."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

HOMONYM_WARNING_RU = (
    "Совпадение по имени не доказывает, что это тот самый человек "
    "(возможен однофамилец). Нужна проверка по документам."
)

REGISTRY_DATE_UNPUBLISHED_RU = "Реестр свою дату обновления не публикует."

SCREEN_PERSON_REGISTRY_RU = (
    "Публичные перечни: Росфинмониторинг, иностранные агенты, OFAC, ЕС, Великобритания, ООН"
)
SCREEN_PERSON_URL = "https://www.fedsfm.ru/documents/terrorists-catalog-portal-act"

FOREIGN_AGENT_REGISTRY_RU = "Реестр иностранных агентов Минюста России"
FOREIGN_AGENT_URL = "https://minjust.gov.ru/ru/documents/7822/"

_MONTHS_RU = {
    1: "января",
    2: "февраля",
    3: "марта",
    4: "апреля",
    5: "мая",
    6: "июня",
    7: "июля",
    8: "августа",
    9: "сентября",
    10: "октября",
    11: "ноября",
    12: "декабря",
}


def format_queried_at_ru(when: datetime | str | None) -> str:
    if when is None:
        return "время запроса не сохранено"
    if isinstance(when, str):
        text = when.replace("Z", "+00:00")
        try:
            dt = datetime.fromisoformat(text)
        except ValueError:
            return when
    else:
        dt = when
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    dt = dt.astimezone(timezone.utc)
    return f"{dt.day} {_MONTHS_RU[dt.month]} {dt.year}, {dt:%H:%M} UTC"


def build_notice_ru(
    *,
    source_registry_ru: str,
    source_url: str,
    queried_at: datetime | str | None,
    data_as_of: str | None,
    has_match: bool,
    registry_date_note: str | None = None,
) -> str:
    when = format_queried_at_ru(queried_at)
    if data_as_of:
        registry_part = f"Данные перечня на {data_as_of}."
    elif registry_date_note:
        registry_part = f"Даты перечней: {registry_date_note}."
    else:
        registry_part = REGISTRY_DATE_UNPUBLISHED_RU
    text = (
        f"Запрошено в реестре «{source_registry_ru}» {when} "
        f"({source_url}). {registry_part}"
    )
    if has_match:
        text = f"{text} {HOMONYM_WARNING_RU}"
    return text


def data_as_of_from_sources(
    sources: list[dict[str, Any]] | None,
) -> tuple[str | None, str]:
    """Взять даты из перечней. Не подставлять сегодняшнюю, не выдумывать одну дату."""
    notes: list[str] = []
    dates: list[str] = []
    for item in sources or []:
        label = str(item.get("title") or item.get("id") or "перечень")
        value = item.get("data_as_of")
        if value:
            text = str(value)
            dates.append(text)
            notes.append(f"{label}: {text}")
        else:
            notes.append(f"{label}: дату обновления не публикует")
    unique = list(dict.fromkeys(dates))
    if len(unique) == 1:
        return unique[0], "; ".join(notes)
    if notes:
        return None, "; ".join(notes)
    return None, REGISTRY_DATE_UNPUBLISHED_RU


def attach_person_notice(
    result: dict[str, Any],
    *,
    source_registry_ru: str,
    source_url: str,
) -> dict[str, Any]:
    if not isinstance(result, dict):
        return result
    if result.get("error"):
        return result
    if result.get("notice_ru"):
        return result
    has_match = bool(result.get("match_found") or result.get("matches"))
    data_as_of, note = data_as_of_from_sources(result.get("sources"))
    queried_at = result.get("queried_at")
    result["source_registry_ru"] = source_registry_ru
    result["source_url"] = source_url
    result["data_as_of"] = data_as_of
    result["data_as_of_note_ru"] = note
    result["homonym_warning_ru"] = HOMONYM_WARNING_RU if has_match else None
    sources = result.get("sources") or []
    has_published_date = any(item.get("data_as_of") for item in sources)
    result["notice_ru"] = build_notice_ru(
        source_registry_ru=source_registry_ru,
        source_url=source_url,
        queried_at=queried_at,
        data_as_of=data_as_of,
        has_match=has_match,
        registry_date_note=(
            note if data_as_of is None and has_published_date else None
        ),
    )
    if has_match:
        disclaimer = str(result.get("disclaimer") or "")
        if HOMONYM_WARNING_RU not in disclaimer:
            result["disclaimer"] = (
                f"{disclaimer} {HOMONYM_WARNING_RU}".strip()
                if disclaimer
                else HOMONYM_WARNING_RU
            )
    return result

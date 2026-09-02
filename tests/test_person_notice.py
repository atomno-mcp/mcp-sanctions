"""Тройка источник / дата / однофамилец на стороне тонкого клиента."""

from __future__ import annotations

from mcp_sanctions.person_notice import (
    HOMONYM_WARNING_RU,
    SCREEN_PERSON_REGISTRY_RU,
    SCREEN_PERSON_URL,
    attach_person_notice,
)


def test_attach_on_match() -> None:
    result = attach_person_notice(
        {
            "match_found": True,
            "matches": [{"record_id": "1"}],
            "sources": [{"id": "ofac_sdn", "data_as_of": "2026-07-30"}],
            "disclaimer": "базовый текст",
            "queried_at": "2026-09-02T10:22:00+00:00",
        },
        source_registry_ru=SCREEN_PERSON_REGISTRY_RU,
        source_url=SCREEN_PERSON_URL,
    )
    assert result["data_as_of"] == "2026-07-30"
    assert result["homonym_warning_ru"] == HOMONYM_WARNING_RU
    assert "однофамилец" in result["notice_ru"]
    assert "однофамилец" in result["disclaimer"]
    assert result["match_found"] is True
    assert "Запрошено в реестре" in result["notice_ru"]
    assert "2 сентября 2026, 10:22 UTC" in result["notice_ru"]
    assert "Данные перечня на 2026-07-30" in result["notice_ru"]
    assert "неизвестна" not in result["notice_ru"]


def test_attach_on_no_match() -> None:
    result = attach_person_notice(
        {
            "match_found": False,
            "matches": [],
            "sources": [],
            "queried_at": "2026-09-02T10:22:00+00:00",
        },
        source_registry_ru=SCREEN_PERSON_REGISTRY_RU,
        source_url=SCREEN_PERSON_URL,
    )
    assert result["data_as_of"] is None
    assert "не публикует" in result["data_as_of_note_ru"]
    assert result["homonym_warning_ru"] is None
    assert "однофамилец" not in result["notice_ru"]
    assert "Запрошено в реестре" in result["notice_ru"]
    assert "2 сентября 2026, 10:22 UTC" in result["notice_ru"]
    assert "не публикует" in result["notice_ru"]
    assert "неизвестна" not in result["notice_ru"]


def test_error_passthrough() -> None:
    raw = {"error": "missing_token"}
    assert attach_person_notice(
        raw,
        source_registry_ru=SCREEN_PERSON_REGISTRY_RU,
        source_url=SCREEN_PERSON_URL,
    ) == raw

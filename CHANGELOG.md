# Changelog

Все заметные изменения фиксируются здесь. Формат — [Keep a Changelog](https://keepachangelog.com/ru/1.1.0/),
версии — [SemVer](https://semver.org/lang/ru/).

## [0.1.2] — 2026-11-23

### Changed

- Обновлён публичный контакт автора пакета.

## [0.1.1] — 2026-09-02

### Added

- В ответах `screen_person` и `screen_foreign_agent` — источник перечня, точное время нашего обращения и отдельно дата самого перечня (если перечень её публикует — берём её; если нет, так и написано; сегодняшнюю дату вместо даты перечня не подставляем) плюс оговорка про однофамильца, когда есть совпадение. Старые поля не менялись.

## [0.1.0] — 2026-07-07

### Added

- Тонкий MCP-клиент `atomno-mcp-sanctions` (open-core: публичный клиент + приватный hosted-сервер).
- 4 тула через hosted API (тариф Pro): `screen_person`, `screen_entity`, `screen_inn`, `list_watchlists`.
- Нейтральные формулировки выдачи и обязательный `disclaimer` в каждом ответе (LR-030).
- CLI argparse (`--help/--version/--transport/--host/--port/--log-level`), env `MCP_SANCTIONS_*`.
- `glama.json`, `Dockerfile`, `server.json`, `py.typed`.

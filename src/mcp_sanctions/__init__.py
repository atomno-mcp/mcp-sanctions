"""atomno-mcp-sanctions — тонкий MCP-клиент скрининга по санкционным перечням.

Проверка физлиц и организаций по публичным перечням (Росфинмониторинг, OFAC,
EU, UK, UN) через hosted API Atomno Labs. Инструмент не выносит суждений о
лице — только нейтральные совпадения с записями перечней (см. disclaimer).
"""

from __future__ import annotations

__version__ = "0.1.2"

__all__ = ["__version__"]

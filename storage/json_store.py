"""Минимальные функции чтения и записи JSON."""

import json
from pathlib import Path
from typing import Any


def save_records(records: list[dict[str, Any]], path: Path) -> None:
    """Сохранить список записей в UTF-8 JSON."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(records, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def load_records(path: Path) -> list[dict[str, Any]]:
    """Прочитать список записей из JSON."""
    with path.open("r", encoding="utf-8") as json_file:
        records = json.load(json_file)
    if not isinstance(records, list) or not all(isinstance(item, dict) for item in records):
        raise ValueError("Ожидался JSON-массив объектов записей")
    return records

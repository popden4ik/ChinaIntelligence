"""Запись и чтение демонстрационной JSON-записи."""

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_RECORD_PATH = PROJECT_ROOT / "data" / "demo_record.json"


def create_demo_record() -> dict[str, Any]:
    """Создать синтетическую запись без неподтверждённых данных о товаре."""
    return {
        "id": "demo-001",
        "record_type": "synthetic_demo",
        "title": "Демонстрационная запись",
        "original_text": "演示记录，不代表真实产品信息",
        "source_url": None,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }


def save_record(record: dict[str, Any], path: Path = DEFAULT_RECORD_PATH) -> None:
    """Сохранить одну запись как UTF-8 JSON."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(record, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def load_record(path: Path = DEFAULT_RECORD_PATH) -> dict[str, Any]:
    """Прочитать JSON-запись."""
    with path.open("r", encoding="utf-8") as json_file:
        record = json.load(json_file)
    if not isinstance(record, dict):
        raise ValueError("Ожидался JSON-объект записи")
    return record


def main() -> None:
    record = create_demo_record()
    save_record(record)
    saved_record = load_record()
    print(f"Демонстрационная запись сохранена: {DEFAULT_RECORD_PATH}")
    # Экранированный вывод работает и в Windows-консолях с узкой кодовой страницей.
    print(json.dumps(saved_record, ensure_ascii=True, indent=2))


if __name__ == "__main__":
    main()

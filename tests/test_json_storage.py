"""Проверки сохранения и чтения JSON-записи."""

import json
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

from app.main import load_record, save_record


class JsonStorageTests(unittest.TestCase):
    def test_save_and_read_record_preserves_chinese_text_and_creation_date(self) -> None:
        record = {
            "id": "test-001",
            "original_text": "X射线系统",
            "source_url": "https://example.invalid/item",
            "created_at": "2026-12-07T10:00:00+00:00",
        }

        with tempfile.TemporaryDirectory() as temporary_directory:
            path = Path(temporary_directory) / "nested" / "record.json"
            save_record(record, path)
            loaded_record = load_record(path)

            self.assertEqual(loaded_record, record)
            self.assertEqual(json.loads(path.read_text(encoding="utf-8")), record)
            datetime.fromisoformat(loaded_record["created_at"])


if __name__ == "__main__":
    unittest.main()

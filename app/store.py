from __future__ import annotations

import json
from pathlib import Path
from threading import Lock
from typing import Any

from app.schemas import IngestResult


class InMemoryStore:
    def __init__(self, path: str = "rfq_results.json") -> None:
        self.path = Path(path)
        self._items: list[dict[str, Any]] = []
        self._lock = Lock()
        self._load()

    def add(
        self,
        result: IngestResult,
        filename: str | None = None,
        source_text: str | None = None,
        source_meta: dict[str, Any] | None = None,
    ) -> None:
        with self._lock:
            self._items.insert(
                0,
                {
                    "filename": filename,
                    "sourceText": source_text,
                    "sourceMeta": source_meta or {},
                    "result": result.model_dump(mode="json"),
                },
            )
            self._persist()

    def all(self) -> list[dict[str, Any]]:
        with self._lock:
            return list(self._items)

    def clear(self) -> None:
        with self._lock:
            self._items.clear()
            self._persist()

    def _load(self) -> None:
        if not self.path.exists():
            return

        try:
            data = json.loads(self.path.read_text())
            if isinstance(data, list):
                self._items = data
        except Exception:
            self._items = []

    def _persist(self) -> None:
        self.path.write_text(json.dumps(self._items, indent=2))


store = InMemoryStore()
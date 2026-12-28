"""Native local memory store built on top of OpenJarvis conventions (no AGPL deps)."""

from __future__ import annotations

import json
import os
import uuid
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path

from integrations.memory.base import MemoryItem
from seyran.paths import ensure_secure_dir, get_memory_dir


def openjarvis_native_available() -> bool:
    """Return True when OpenJarvis native memory classes are importable."""
    try:
        from openjarvis.memory import LocalFactStore  # noqa: F401, PLC0415

        return True
    except Exception:
        return False


class NativeMemoryStore:
    """Local JSON memory store persisted outside the repo under SEYRAN_HOME/memory/."""

    backend_name = "openjarvis-native"

    def __init__(self, *, home: Path | None = None) -> None:
        self._dir = ensure_secure_dir(get_memory_dir(home))
        self._path = self._dir / "facts.json"

    def _load(self) -> list[MemoryItem]:
        if not self._path.is_file():
            return []
        try:
            raw = json.loads(self._path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return []
        items: list[MemoryItem] = []
        if isinstance(raw, list):
            for entry in raw:
                if isinstance(entry, dict) and "item_id" in entry and "content" in entry:
                    items.append(
                        MemoryItem(
                            item_id=str(entry["item_id"]),
                            content=str(entry["content"]),
                            tags=[str(t) for t in entry.get("tags", [])],
                            created_at=str(entry.get("created_at", "")),
                            source=str(entry.get("source", self.backend_name)),
                        )
                    )
        return items

    def _save(self, items: list[MemoryItem]) -> None:
        ensure_secure_dir(self._dir)
        self._path.write_text(
            json.dumps([asdict(item) for item in items], indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        if os.name == "posix":
            try:
                os.chmod(self._path, 0o600)
            except OSError:
                pass

    def remember(self, content: str, *, tags: list[str] | None = None) -> MemoryItem:
        cleaned = content.strip()
        if not cleaned:
            raise ValueError("El contenido de memoria no puede estar vacío.")
        item = MemoryItem(
            item_id=uuid.uuid4().hex[:12],
            content=cleaned,
            tags=[t.strip().lower() for t in (tags or []) if t.strip()],
            created_at=datetime.now(timezone.utc).isoformat(),
            source=self.backend_name,
        )
        items = self._load()
        items.append(item)
        self._save(items)
        return item

    def recall(self, query: str, *, limit: int = 10) -> list[MemoryItem]:
        tokens = [tok for tok in query.lower().split() if tok]
        items = self._load()
        if not tokens:
            return items[-limit:]
        scored: list[tuple[int, MemoryItem]] = []
        for item in items:
            haystack = f"{item.content} {' '.join(item.tags)}".lower()
            score = sum(1 for tok in tokens if tok in haystack)
            if score > 0:
                scored.append((score, item))
        scored.sort(key=lambda pair: (pair[0], pair[1].created_at), reverse=True)
        return [item for _score, item in scored[:limit]]

    def list_items(self, *, limit: int = 50) -> list[MemoryItem]:
        return self._load()[-limit:]

    def forget(self, item_id: str) -> bool:
        items = self._load()
        filtered = [item for item in items if item.item_id != item_id]
        if len(filtered) == len(items):
            return False
        self._save(filtered)
        return True

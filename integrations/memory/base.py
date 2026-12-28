"""Abstract memory types shared by native and optional external backends."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol


@dataclass(frozen=True)
class MemoryItem:
    """Inspectable durable memory entry."""

    item_id: str
    content: str
    tags: list[str] = field(default_factory=list)
    created_at: str = ""
    source: str = "native"


class MemoryStore(Protocol):
    """Unified interface for Seyran memory backends."""

    backend_name: str

    def remember(self, content: str, *, tags: list[str] | None = None) -> MemoryItem: ...

    def recall(self, query: str, *, limit: int = 10) -> list[MemoryItem]: ...

    def list_items(self, *, limit: int = 50) -> list[MemoryItem]: ...

    def forget(self, item_id: str) -> bool: ...

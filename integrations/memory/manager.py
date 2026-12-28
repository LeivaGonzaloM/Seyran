"""Memory backend selector with automatic fallback to OpenJarvis-native storage."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from integrations.memory.base import MemoryStore
from integrations.memory.native import NativeMemoryStore, openjarvis_native_available
from integrations.memory.openviking import OpenVikingClient
from seyran.config import load_connectors


@dataclass(frozen=True)
class MemoryStatus:
    """Status snapshot of native and optional external memory backends."""

    active_backend: str
    openjarvis_native_ready: bool
    openviking_enabled: bool
    openviking_url: str
    openviking_reachable: bool
    fallback_active: bool
    native_count: int


def get_memory_status(home: Path | None = None) -> MemoryStatus:
    """Inspect active memory configuration without requiring OpenViking."""
    connectors = load_connectors(home)
    ov_url = os.environ.get("OPENVIKING_BASE_URL", "").strip()
    ov_enabled = connectors.openviking_enabled and bool(ov_url)
    ov_reachable = False
    if ov_enabled:
        ov_reachable = OpenVikingClient(ov_url).health()
    native = NativeMemoryStore(home=home)
    fallback = ov_enabled and not ov_reachable
    active = "openviking-http" if (ov_enabled and ov_reachable) else "openjarvis-native"
    return MemoryStatus(
        active_backend=active,
        openjarvis_native_ready=openjarvis_native_available(),
        openviking_enabled=connectors.openviking_enabled,
        openviking_url=ov_url,
        openviking_reachable=ov_reachable,
        fallback_active=fallback,
        native_count=len(native.list_items(limit=10000)),
    )


def get_memory_store(home: Path | None = None) -> tuple[MemoryStore, bool]:
    """Return (active_store, used_fallback)."""
    connectors = load_connectors(home)
    ov_url = os.environ.get("OPENVIKING_BASE_URL", "").strip()
    if connectors.openviking_enabled and ov_url:
        ov = OpenVikingClient(ov_url)
        if ov.health():
            return ov, False
        return NativeMemoryStore(home=home), True
    return NativeMemoryStore(home=home), False

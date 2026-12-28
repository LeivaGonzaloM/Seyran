"""Optional OpenViking HTTP client (external AGPL-3.0 service) + native fallback."""

from integrations.memory.base import MemoryItem, MemoryStore
from integrations.memory.manager import MemoryStatus, get_memory_status, get_memory_store
from integrations.memory.native import NativeMemoryStore
from integrations.memory.openviking import OpenVikingClient

__all__ = [
    "MemoryItem",
    "MemoryStatus",
    "MemoryStore",
    "NativeMemoryStore",
    "OpenVikingClient",
    "get_memory_status",
    "get_memory_store",
]

"""Optional HTTP client for an external OpenViking server (AGPL-3.0 boundary).

Seyran NEVER copies or vendors OpenViking server code. This module only speaks
HTTP/JSON to a separately hosted OpenViking instance when explicitly enabled.
"""

from __future__ import annotations

import os
from datetime import datetime, timezone

import httpx

from integrations.memory.base import MemoryItem


class OpenVikingClient:
    """Thin optional HTTP adapter for an external OpenViking context server."""

    backend_name = "openviking-http"

    def __init__(
        self,
        base_url: str,
        *,
        api_key: str | None = None,
        timeout: float = 5.0,
        client: httpx.Client | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self._api_key = api_key if api_key is not None else os.environ.get("OPENVIKING_API_KEY", "")
        self._timeout = timeout
        self._client = client

    def _headers(self) -> dict[str, str]:
        headers = {"Content-Type": "application/json"}
        if self._api_key:
            headers["Authorization"] = f"Bearer {self._api_key}"
        return headers

    def health(self) -> bool:
        if not self.base_url:
            return False
        owns = self._client is None
        http = self._client or httpx.Client(timeout=self._timeout)
        try:
            resp = http.get(
                f"{self.base_url}/health", headers=self._headers(), timeout=self._timeout
            )
            return resp.status_code < 400
        except Exception:
            return False
        finally:
            if owns:
                http.close()

    def remember(self, content: str, *, tags: list[str] | None = None) -> MemoryItem:
        owns = self._client is None
        http = self._client or httpx.Client(timeout=self._timeout)
        try:
            payload = {"content": content, "tags": tags or []}
            resp = http.post(
                f"{self.base_url}/api/v1/memories",
                json=payload,
                headers=self._headers(),
                timeout=self._timeout,
            )
            resp.raise_for_status()
            data = resp.json()
            return MemoryItem(
                item_id=str(data.get("id", "")),
                content=content,
                tags=tags or [],
                created_at=str(data.get("created_at", datetime.now(timezone.utc).isoformat())),
                source=self.backend_name,
            )
        finally:
            if owns:
                http.close()

    def recall(self, query: str, *, limit: int = 10) -> list[MemoryItem]:
        owns = self._client is None
        http = self._client or httpx.Client(timeout=self._timeout)
        try:
            resp = http.post(
                f"{self.base_url}/api/v1/search",
                json={"query": query, "limit": limit},
                headers=self._headers(),
                timeout=self._timeout,
            )
            resp.raise_for_status()
            data = resp.json()
            raw_items = data.get("results", data.get("items", [])) if isinstance(data, dict) else []
            return [
                MemoryItem(
                    item_id=str(item.get("id", "")),
                    content=str(item.get("content", item.get("text", ""))),
                    tags=[str(t) for t in item.get("tags", [])],
                    created_at=str(item.get("created_at", "")),
                    source=self.backend_name,
                )
                for item in raw_items
                if isinstance(item, dict)
            ]
        finally:
            if owns:
                http.close()

    def list_items(self, *, limit: int = 50) -> list[MemoryItem]:
        return self.recall("", limit=limit)

    def forget(self, item_id: str) -> bool:
        owns = self._client is None
        http = self._client or httpx.Client(timeout=self._timeout)
        try:
            resp = http.delete(
                f"{self.base_url}/api/v1/memories/{item_id}",
                headers=self._headers(),
                timeout=self._timeout,
            )
            return resp.status_code < 400
        finally:
            if owns:
                http.close()

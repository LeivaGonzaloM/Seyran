"""Tests for native memory and optional OpenViking HTTP adapter (no AGPL code)."""

from __future__ import annotations

import json
import os
from pathlib import Path

import httpx
from click.testing import CliRunner

from integrations.memory import NativeMemoryStore, OpenVikingClient, get_memory_store
from seyran.cli import cli
from seyran.config import ConnectorsConfig, save_connectors
from seyran.paths import SEYRAN_HOME_ENV


def test_native_memory_crud_and_permissions(tmp_path: Path) -> None:
    store = NativeMemoryStore(home=tmp_path)
    a = store.remember("Preferencia: respuestas concisas en español", tags=["style", "lang"])
    store.remember("Proyecto actual: agente local sobre OpenJarvis", tags=["project"])

    hits = store.recall("OpenJarvis")
    assert len(hits) == 1
    assert "OpenJarvis" in hits[0].content

    fact_file = tmp_path / "memory" / "facts.json"
    if os.name == "posix":
        assert (fact_file.stat().st_mode & 0o777) == 0o600

    assert store.forget(a.item_id) is True
    assert store.forget("missing-id") is False
    assert len(store.list_items()) == 1


def test_openviking_http_client_mocked() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/health":
            return httpx.Response(200, json={"status": "ok"})
        if request.url.path == "/api/v1/memories" and request.method == "POST":
            return httpx.Response(200, json={"id": "ov-1", "created_at": "2026-12-28T00:00:00Z"})
        if request.url.path == "/api/v1/search":
            return httpx.Response(
                200,
                json={"results": [{"id": "ov-1", "content": "fact from viking", "tags": ["t"]}]},
            )
        if request.url.path == "/api/v1/memories/ov-1" and request.method == "DELETE":
            return httpx.Response(200, json={"deleted": True})
        return httpx.Response(404)

    http = httpx.Client(transport=httpx.MockTransport(handler))
    client = OpenVikingClient("http://127.0.0.1:9999", client=http)
    assert client.health() is True
    saved = client.remember("fact from viking", tags=["t"])
    assert saved.item_id == "ov-1"
    found = client.recall("viking")
    assert found[0].content == "fact from viking"
    assert client.forget("ov-1") is True


def test_memory_manager_falls_back_to_native_when_openviking_offline(
    tmp_path: Path, monkeypatch
) -> None:
    save_connectors(ConnectorsConfig(openviking_enabled=True), home=tmp_path)
    monkeypatch.setenv("OPENVIKING_BASE_URL", "http://127.0.0.1:1")
    store, used_fallback = get_memory_store(tmp_path)
    assert store.backend_name == "openjarvis-native"
    assert used_fallback is True


def test_cli_memory_workflow(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv(SEYRAN_HOME_ENV, str(tmp_path))
    runner = CliRunner()
    res_status = runner.invoke(cli, ["memory", "status"])
    assert res_status.exit_code == 0, res_status.output
    assert "openjarvis-native" in res_status.output

    res_rem = runner.invoke(cli, ["memory", "remember", "Nota clave", "--tag", "demo"])
    assert res_rem.exit_code == 0, res_rem.output
    res_rec = runner.invoke(cli, ["memory", "recall", "clave"])
    assert res_rec.exit_code == 0, res_rec.output
    assert "Nota clave" in res_rec.output

    raw = json.loads((tmp_path / "memory" / "facts.json").read_text(encoding="utf-8"))
    item_id = raw[0]["item_id"]
    res_del = runner.invoke(cli, ["memory", "forget", item_id])
    assert res_del.exit_code == 0, res_del.output

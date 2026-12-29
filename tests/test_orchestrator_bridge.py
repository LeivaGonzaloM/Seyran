"""Tests for live web search, multi-engine orchestrator, and WhatsApp bridge runner."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from integrations.whatsapp.bridge_runner import _jid_to_e164
from seyran.router.orchestrator import get_orchestra_team, run_orchestrated_task
from seyran.web_console.server import TOKEN_HEADER_NAME, create_app
from seyran.web_search import should_search_web


def test_should_search_web_heuristic() -> None:
    assert should_search_web("¿Qué noticias hay hoy?") is True
    assert should_search_web("Busca el precio actual del dólar") is True
    assert should_search_web("Hola, ¿cómo estás?") is False


def test_jid_to_e164() -> None:
    assert _jid_to_e164("5491112345678@s.whatsapp.net") == "+5491112345678"
    assert _jid_to_e164("5491112345678:12@s.whatsapp.net") == "+5491112345678"


def test_orchestra_team_and_api_endpoints(tmp_path: Path) -> None:
    team = get_orchestra_team(tmp_path)
    ids = {e.engine_id for e in team}
    assert {
        "web-search",
        "ollama-local",
        "opencode",
        "claude-cli",
        "openrouter-free",
        "gemini-cli",
        "gemini-api",
        "browser-mcp",
    } <= ids

    steps = run_orchestrated_task("Plan web app", area="auto", include_web=False, home=tmp_path)
    assert steps

    token = "orch-test-token"
    app = create_app(home=tmp_path, session_token=token)
    client = TestClient(app)
    headers = {TOKEN_HEADER_NAME: token}

    res_team = client.get("/api/orchestrate/team", headers=headers)
    assert res_team.status_code == 200
    assert len(res_team.json()["team"]) >= 8

    res_br = client.get("/api/whatsapp/bridge/status", headers=headers)
    assert res_br.status_code == 200
    assert "status" in res_br.json()


def test_whatsapp_history_sync_deduplicates(tmp_path: Path) -> None:
    from integrations.whatsapp import list_live_feed, sync_history_events  # noqa: PLC0415

    events = [
        {
            "msg_id": "m1",
            "sender": "+5491100000001",
            "direction": "inbound",
            "role": "master",
            "action": "history_sync",
            "content": "Primer mensaje sincronizado",
            "timestamp": "2026-12-29T01:00:00+00:00",
        },
        {
            "msg_id": "m2",
            "sender": "+5491100000002",
            "direction": "outbound",
            "role": "agent",
            "action": "history_sync",
            "content": "Respuesta histórica",
            "timestamp": "2026-12-29T01:01:00+00:00",
        },
    ]
    assert sync_history_events(events, home=tmp_path) == 2
    assert sync_history_events(events, home=tmp_path) == 0
    feed = list_live_feed(home=tmp_path)
    assert len(feed) == 2
    assert feed[0]["msg_id"] == "m1"
    assert feed[1]["msg_id"] == "m2"

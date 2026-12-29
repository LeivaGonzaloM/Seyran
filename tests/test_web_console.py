"""Tests for the localhost-only Seyran web console."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from seyran.llm_client import ChatReply, OllamaStatus
from seyran.web_console.server import (
    TOKEN_HEADER_NAME,
    assert_loopback_host,
    create_app,
    find_free_port,
)


def test_assert_loopback_host_rejects_public_bind() -> None:
    assert assert_loopback_host("127.0.0.1") == "127.0.0.1"
    assert assert_loopback_host("localhost") == "localhost"
    with pytest.raises(ValueError, match="localhost"):
        assert_loopback_host("0.0.0.0")
    with pytest.raises(ValueError, match="localhost"):
        assert_loopback_host("192.168.1.10")


def test_find_free_port_returns_valid_ephemeral_port() -> None:
    port = find_free_port("127.0.0.1")
    assert 1024 <= port <= 65535


def test_web_console_security_and_api_flows(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(
        "seyran.web_console.server.check_ollama",
        lambda host: OllamaStatus(reachable=True, host=host, models=["mock:7b"]),
    )
    monkeypatch.setattr(
        "seyran.web_console.server.chat_completion",
        lambda messages, identity, runtime: ChatReply(
            ok=True,
            content=f"Eco desde {identity.agent_name}: {messages[-1]['content']}",
            model="mock:7b",
            host=runtime.ollama_host,
        ),
    )

    token = "test-session-token-12345"
    app = create_app(home=tmp_path, session_token=token)
    client = TestClient(app)

    # Index sets strict session cookie and injects token
    res_index = client.get("/")
    assert res_index.status_code == 200
    assert token in res_index.text
    assert res_index.headers["x-frame-options"] == "DENY"

    # Reject DNS-rebinding Host header
    res_host = client.get("/api/status", headers={"Host": "evil.example.com"})
    assert res_host.status_code == 403

    # Reject cross-origin requests
    res_origin = client.get(
        "/api/status",
        headers={"Origin": "https://evil.example.com", TOKEN_HEADER_NAME: token},
    )
    assert res_origin.status_code == 403

    # Fresh client without cookie/token is blocked
    anon = TestClient(app)
    assert anon.get("/api/status").status_code == 403

    headers = {TOKEN_HEADER_NAME: token}
    res_status = client.get("/api/status", headers=headers)
    assert res_status.status_code == 200
    assert res_status.json()["ollama"]["reachable"] is True

    # Update identity and verify it affects chat & persists
    res_id = client.post(
        "/api/config/identity",
        headers=headers,
        json={
            "agent_name": "Helios",
            "language": "es",
            "master_name": "Jordan",
            "form_of_address": "",
            "master_role": "Researcher",
            "master_projects": ["P1"],
            "master_preferences": "Brief",
        },
    )
    assert res_id.status_code == 200
    assert "Helios" in res_id.json()["system_prompt"]

    res_chat = client.post(
        "/api/chat",
        headers=headers,
        json={"message": "Hola mundo", "session_id": "web_test"},
    )
    assert res_chat.status_code == 200
    assert res_chat.json()["ok"] is True
    assert "Eco desde Helios: Hola mundo" == res_chat.json()["content"]

    res_hist = client.get("/api/history?session_id=web_test", headers=headers)
    assert res_hist.status_code == 200
    assert len(res_hist.json()["messages"]) == 2

    res_conn = client.post(
        "/api/connectors",
        headers=headers,
        json={
            "opencode_enabled": True,
            "openrouter_enabled": False,
            "claude_enabled": False,
            "gemini_enabled": False,
            "gemini_cli_enabled": False,
            "openviking_enabled": False,
            "external_data_warning": True,
        },
    )
    assert res_conn.status_code == 200
    assert client.get("/api/connectors", headers=headers).json()["opencode_enabled"] is True

    res_tune = client.post("/api/tune", headers=headers, json={"apply": True})
    assert res_tune.status_code == 200
    assert res_tune.json()["applied"] is True

    # Attachment upload & replay inside chat history
    res_up = client.post(
        "/api/chat/upload",
        headers=headers,
        data={"session_id": "up_s1", "message": "Analiza este archivo"},
        files={"file": ("notes.txt", b"contenido de prueba", "text/plain")},
    )
    assert res_up.status_code == 200
    up_json = res_up.json()
    assert up_json["ok"] is True
    assert client.get(up_json["attachment_url"], headers=headers).status_code == 200
    up_hist = client.get("/api/history?session_id=up_s1", headers=headers).json()["messages"]
    assert up_hist[0]["attachment_name"] == "notes.txt"
    assert up_hist[0]["attachment_url"] == up_json["attachment_url"]

    # Local credentials vault API never echoes raw secret values
    fake_key = "dummy-secret-never-echo-987654"
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    res_sec_save = client.post(
        "/api/secrets",
        headers=headers,
        json={"key": "OPENROUTER_API_KEY", "value": fake_key},
    )
    assert res_sec_save.status_code == 200
    assert fake_key not in res_sec_save.text
    res_sec_get = client.get("/api/secrets", headers=headers)
    assert res_sec_get.status_code == 200
    assert fake_key not in res_sec_get.text
    by_key = {item["key"]: item["configured"] for item in res_sec_get.json()["keys"]}
    assert by_key["OPENROUTER_API_KEY"] is True
    # Clean up test value from process env
    res_sec_clear = client.post(
        "/api/secrets",
        headers=headers,
        json={"key": "OPENROUTER_API_KEY", "value": ""},
    )
    assert res_sec_clear.status_code == 200
    by_key_after = {item["key"]: item["configured"] for item in res_sec_clear.json()["keys"]}
    assert by_key_after["OPENROUTER_API_KEY"] is False

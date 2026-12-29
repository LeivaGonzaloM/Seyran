"""Tests for optional profile login, avatar uploads, and auto-launch CLI."""

from __future__ import annotations

import os
from pathlib import Path

from click.testing import CliRunner
from fastapi.testclient import TestClient

from seyran.cli import cli
from seyran.profile_auth import (
    disable_profile_login,
    find_avatar,
    load_auth_config,
    save_avatar,
    set_profile_login,
    verify_profile_login,
)
from seyran.web_console.server import TOKEN_HEADER_NAME, create_app

_TINY_PNG = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
    b"\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc\xf8\xcf\xc0"
    b"\x00\x00\x03\x01\x01\x00\x18\xdd\x8d\xb0\x00\x00\x00\x00IEND\xaeB`\x82"
)


def test_profile_auth_hash_and_disable(tmp_path: Path) -> None:
    assert load_auth_config(tmp_path).enabled is False
    assert verify_profile_login("any", "any", home=tmp_path) is True

    set_profile_login("master_user", "s3cret", home=tmp_path)
    cfg = load_auth_config(tmp_path)
    assert cfg.enabled is True
    assert cfg.username == "master_user"
    assert "s3cret" not in cfg.password_hash

    assert verify_profile_login("master_user", "s3cret", home=tmp_path) is True
    assert verify_profile_login("master_user", "wrong", home=tmp_path) is False
    assert verify_profile_login("other", "s3cret", home=tmp_path) is False

    disable_profile_login(home=tmp_path)
    assert load_auth_config(tmp_path).enabled is False


def test_avatar_save_permissions_and_web_flow(tmp_path: Path) -> None:
    path = save_avatar("agent", _TINY_PNG, "image/png", home=tmp_path)
    assert path.is_file()
    if os.name == "posix":
        assert (path.stat().st_mode & 0o777) == 0o600
    assert find_avatar("agent", home=tmp_path) is not None

    token = "avatar-test-token"
    app = create_app(home=tmp_path, session_token=token)
    client = TestClient(app)
    headers = {TOKEN_HEADER_NAME: token}

    # Fetch existing agent avatar
    res_get = client.get("/api/avatar/agent", headers=headers)
    assert res_get.status_code == 200
    assert res_get.headers["content-type"].startswith("image/png")

    # Upload user avatar
    res_up = client.post(
        "/api/avatar/user",
        headers=headers,
        files={"file": ("me.png", _TINY_PNG, "image/png")},
    )
    assert res_up.status_code == 200
    assert find_avatar("user", home=tmp_path) is not None

    # Enable optional login -> blocks unauthenticated /api/status
    res_cfg = client.post(
        "/api/auth/configure",
        headers=headers,
        json={"enabled": True, "username": "pilot", "password": "goldpassword"},
    )
    assert res_cfg.status_code == 200

    anon = TestClient(app)
    assert anon.get("/api/status", headers=headers).status_code == 401
    bad_login = anon.post(
        "/api/auth/login",
        headers=headers,
        json={"username": "pilot", "password": "bad"},
    )
    assert bad_login.status_code == 401

    good_login = anon.post(
        "/api/auth/login",
        headers=headers,
        json={"username": "pilot", "password": "goldpassword"},
    )
    assert good_login.status_code == 200
    assert anon.get("/api/status", headers=headers).status_code == 200

    # Delete avatar
    assert anon.delete("/api/avatar/user", headers=headers).status_code == 200
    assert find_avatar("user", home=tmp_path) is None


def test_bare_seyran_launches_console_with_open_browser(monkeypatch) -> None:
    called: dict[str, object] = {}

    def fake_run_console(*, host, port, open_browser, home):
        called["host"] = host
        called["port"] = port
        called["open_browser"] = open_browser

    monkeypatch.setattr("seyran.cli.run_console", fake_run_console)
    runner = CliRunner()
    res = runner.invoke(cli, [])
    assert res.exit_code == 0
    assert called["host"] == "127.0.0.1"
    assert called["port"] == 0
    assert called["open_browser"] is True


def test_web_whatsapp_dual_number_validation(tmp_path: Path) -> None:
    token = "wa-test-token"
    app = create_app(home=tmp_path, session_token=token)
    client = TestClient(app)
    headers = {TOKEN_HEADER_NAME: token}

    # Same phone rejected
    bad_same = client.post(
        "/api/whatsapp",
        headers=headers,
        json={
            "enabled": True,
            "master_phone": "+5491100000001",
            "agent_phone": "+5491100000001",
            "other_chats_mode": "relay",
        },
    )
    assert bad_same.status_code == 400

    # auto_reply without instructions rejected
    bad_auto = client.post(
        "/api/whatsapp",
        headers=headers,
        json={
            "enabled": True,
            "master_phone": "+5491100000001",
            "agent_phone": "+5491100000002",
            "other_chats_mode": "auto_reply",
            "other_chats_instructions": "",
        },
    )
    assert bad_auto.status_code == 400

    ok_save = client.post(
        "/api/whatsapp",
        headers=headers,
        json={
            "enabled": True,
            "master_phone": "+5491100000001",
            "agent_phone": "+5491100000002",
            "other_chats_mode": "auto_reply",
            "relay_to_master": True,
            "other_chats_instructions": "Solo confirmar recepción.",
        },
    )
    assert ok_save.status_code == 200
    saved = client.get("/api/whatsapp", headers=headers).json()
    assert saved["master_phone"] == "+5491100000001"
    assert saved["agent_phone"] == "+5491100000002"
    assert saved["other_chats_instructions"] == "Solo confirmar recepción."

    # Live WhatsApp feed & queued send
    res_send = client.post(
        "/api/whatsapp/send",
        headers=headers,
        json={"message": "Ping desde consola"},
    )
    assert res_send.status_code == 200
    feed = client.get("/api/whatsapp/feed", headers=headers).json()
    assert feed["pending_queue"] == 1
    assert feed["feed"][-1]["content"] == "Ping desde consola"

"""Tests for terminal chat CLI and Ollama local-only guard."""

from __future__ import annotations

from pathlib import Path

from click.testing import CliRunner

from seyran.cli import cli
from seyran.config import IdentityConfig, RuntimeConfig
from seyran.llm_client import ChatReply, chat_completion, is_local_url
from seyran.paths import SEYRAN_HOME_ENV


def test_is_local_url_and_non_local_block() -> None:
    assert is_local_url("http://127.0.0.1:11434") is True
    assert is_local_url("http://localhost:11434") is True
    assert is_local_url("https://api.example.com") is False

    reply = chat_completion(
        [{"role": "user", "content": "hi"}],
        identity=IdentityConfig(),
        runtime=RuntimeConfig(ollama_host="https://api.example.com"),
    )
    assert reply.ok is False
    assert "localhost" in (reply.error or "")


def test_cli_chat_single_turn_and_history(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv(SEYRAN_HOME_ENV, str(tmp_path))
    monkeypatch.setattr(
        "seyran.chat.chat_completion",
        lambda messages, identity, runtime: ChatReply(
            ok=True,
            content="Respuesta local verificada.",
            model="mock:7b",
            host=runtime.ollama_host,
        ),
    )

    runner = CliRunner()
    res = runner.invoke(cli, ["chat", "--session", "s1", "--message", "Hola"])
    assert res.exit_code == 0, res.output
    assert "Respuesta local verificada." in res.output

    hist = runner.invoke(cli, ["chat", "--session", "s1", "--history"])
    assert hist.exit_code == 0, hist.output
    assert "Hola" in hist.output
    assert "Respuesta local verificada." in hist.output


def test_cli_web_rejects_non_loopback_host() -> None:
    runner = CliRunner()
    res = runner.invoke(cli, ["web", "--host", "0.0.0.0"])
    assert res.exit_code != 0
    assert "localhost" in res.output

"""Tests for identity persistence, voice catalog, TTS/STT adapters, and voice CLI/API."""

from __future__ import annotations

import platform
import shutil
from pathlib import Path

from click.testing import CliRunner
from fastapi.testclient import TestClient

from seyran.cli import cli
from seyran.config import IdentityConfig, load_identity, save_identity
from seyran.paths import SEYRAN_HOME_ENV
from seyran.voice.adapter import (
    SpeechTestResult,
    detect_voice_capabilities,
    synthesize_speech,
)
from seyran.voice.catalog import default_voice_for_language, list_voices
from seyran.web_console.server import TOKEN_HEADER_NAME, create_app


def test_default_voice_for_language() -> None:
    assert default_voice_for_language("es", "kokoro") == "ef_dora"
    assert default_voice_for_language("en-US", "kokoro") == "af_heart"
    assert default_voice_for_language("pt-BR", "kokoro") == "pf_dora"


def test_list_voices_filters_by_language() -> None:
    voices = list_voices(language="es", include_fallbacks=False)
    assert voices
    assert all(v.language == "es" for v in voices)
    assert any(v.voice_id == "ef_dora" for v in voices)


def test_detect_voice_capabilities() -> None:
    caps = detect_voice_capabilities("es")
    assert isinstance(caps.kokoro_installed, bool)
    assert isinstance(caps.faster_whisper_installed, bool)
    assert isinstance(caps.openjarvis_tts_loaded, bool)
    assert isinstance(caps.openjarvis_speech_loaded, bool)


def test_synthesize_speech_uses_fallback_when_kokoro_missing(monkeypatch) -> None:
    monkeypatch.setattr(
        "seyran.voice.adapter._try_kokoro",
        lambda text, **kw: SpeechTestResult(
            ok=False,
            backend_used="kokoro",
            voice_id=kw.get("voice_id", ""),
            language=kw.get("language", "es"),
            error="kokoro missing",
        ),
    )
    identity = IdentityConfig(agent_name="Seyran", language="es", voice_backend="kokoro")
    if platform.system() == "Darwin" and shutil.which("say"):
        res = synthesize_speech("Hola mundo", identity=identity, allow_fallback=True)
        assert res.ok is True
        assert res.backend_used == "macos-say"
        assert res.fallback_used is True
        assert res.audio_bytes_len > 0
        assert res.warnings
    else:
        res = synthesize_speech("Hola mundo", identity=identity, allow_fallback=False)
        assert res.ok is False


def test_identity_and_voice_persist_across_reload(tmp_path: Path) -> None:
    ident = IdentityConfig(
        agent_name="Iris",
        language="es",
        voice_backend="kokoro",
        voice_id="em_alex",
        stt_model="base",
    )
    ident.master.preferred_name = "Morgan"
    save_identity(ident, home=tmp_path)

    reloaded = load_identity(tmp_path)
    assert reloaded.agent_name == "Iris"
    assert reloaded.voice_id == "em_alex"
    assert reloaded.stt_model == "base"
    assert reloaded.master.preferred_name == "Morgan"


def test_cli_voice_commands(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv(SEYRAN_HOME_ENV, str(tmp_path))
    runner = CliRunner()

    res_list = runner.invoke(cli, ["voice", "list", "--lang", "es", "--no-fallbacks"])
    assert res_list.exit_code == 0, res_list.output
    assert "ef_dora" in res_list.output

    res_set = runner.invoke(
        cli,
        [
            "voice",
            "set",
            "em_alex",
            "--backend",
            "kokoro",
            "--language",
            "es",
            "--stt-model",
            "base",
        ],
    )
    assert res_set.exit_code == 0, res_set.output
    loaded = load_identity(tmp_path)
    assert loaded.voice_id == "em_alex"
    assert loaded.stt_model == "base"

    res_status = runner.invoke(cli, ["voice", "status"])
    assert res_status.exit_code == 0, res_status.output
    assert "em_alex" in res_status.output

    if platform.system() == "Darwin" and shutil.which("say"):
        res_test = runner.invoke(cli, ["voice", "test", "Prueba local"])
        assert res_test.exit_code == 0, res_test.output
        assert "OK" in res_test.output


def test_web_console_voice_endpoints(tmp_path: Path) -> None:
    token = "voice-test-token"
    app = create_app(home=tmp_path, session_token=token)
    client = TestClient(app)
    headers = {TOKEN_HEADER_NAME: token}

    res_get = client.get("/api/voice", headers=headers)
    assert res_get.status_code == 200
    assert "capabilities" in res_get.json()

    res_post = client.post(
        "/api/voice",
        headers=headers,
        json={
            "voice_backend": "macos-say",
            "voice_id": "Monica",
            "stt_model": "small",
            "language": "es",
        },
    )
    assert res_post.status_code == 200
    assert res_post.json()["voice_id"] == "Monica"

    assert load_identity(tmp_path).voice_backend == "macos-say"
    assert load_identity(tmp_path).voice_id == "Monica"


def test_web_audio_voice_chat_and_replay(tmp_path: Path, monkeypatch) -> None:
    from seyran.llm_client import ChatReply  # noqa: PLC0415

    monkeypatch.setattr(
        "seyran.web_console.server.chat_completion",
        lambda messages, identity, runtime: ChatReply(
            ok=True,
            content="Recibido por voz.",
            model="mock:7b",
            host=runtime.ollama_host,
        ),
    )

    def fake_synth(text, *, identity, output_path=None, allow_fallback=True):
        if output_path is not None:
            output_path.write_bytes(b"RIFF0000WAVEfmt ")
        return SpeechTestResult(
            ok=True,
            backend_used="espeak-ng",
            voice_id="es",
            language="es",
            audio_bytes_len=16,
            output_path=str(output_path) if output_path else "",
            fallback_used=True,
        )

    monkeypatch.setattr("seyran.web_console.server.synthesize_speech", fake_synth)

    token = "audio-test-token"
    app = create_app(home=tmp_path, session_token=token)
    client = TestClient(app)
    headers = {TOKEN_HEADER_NAME: token}

    # Path traversal blocked
    assert client.get("/api/audio/../../etc/passwd", headers=headers).status_code in {400, 404}

    res_speak = client.post("/api/voice/speak", headers=headers, json={"text": "Hola"})
    assert res_speak.status_code == 200
    speak_url = res_speak.json()["audio_url"]
    assert client.get(speak_url, headers=headers).status_code == 200

    res_vc = client.post(
        "/api/chat/voice",
        headers=headers,
        data={"session_id": "voice_s1", "transcript": "Hola Seyran"},
        files={"file": ("note.webm", b"\x1aE\xdf\xa3fakeaudio", "audio/webm")},
    )
    assert res_vc.status_code == 200
    payload = res_vc.json()
    assert payload["ok"] is True
    assert payload["reply_text"] == "Recibido por voz."
    assert client.get(payload["user_audio_url"], headers=headers).status_code == 200
    assert client.get(payload["reply_audio_url"], headers=headers).status_code == 200

    hist = client.get("/api/history?session_id=voice_s1", headers=headers).json()["messages"]
    assert len(hist) == 2
    assert hist[0]["audio_url"] == payload["user_audio_url"]
    assert hist[1]["audio_url"] == payload["reply_audio_url"]

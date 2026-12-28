"""FastAPI local web console bound strictly to 127.0.0.1."""

from __future__ import annotations

import secrets
import socket
import webbrowser
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import uvicorn
from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request
from fastapi.responses import HTMLResponse, JSONResponse
from pydantic import BaseModel, Field

from seyran import __version__
from seyran.config import (
    ConnectorsConfig,
    IdentityConfig,
    MasterContext,
    load_channels,
    load_connectors,
    load_identity,
    load_runtime,
    render_system_prompt,
    save_connectors,
    save_identity,
)
from seyran.hardware import apply_tuning, detect_hardware, recommend_profile
from seyran.history import (
    DEFAULT_SESSION_ID,
    append_message,
    clear_session,
    list_sessions,
    load_messages,
)
from seyran.llm_client import chat_completion, check_ollama
from seyran.openjarvis_bridge import inspect_openjarvis
from seyran.paths import get_seyran_home
from seyran.voice import detect_voice_capabilities, list_voices

ALLOWED_LOOPBACK_HOSTS = {"127.0.0.1", "localhost", "::1"}
TOKEN_COOKIE_NAME = "seyran_session_token"
TOKEN_HEADER_NAME = "x-seyran-token"
_STATIC_INDEX = Path(__file__).resolve().parent / "static" / "index.html"


def assert_loopback_host(host: str) -> str:
    """Reject non-loopback bind addresses to keep the console strictly local."""
    normalized = host.strip().lower()
    if normalized not in ALLOWED_LOOPBACK_HOSTS:
        raise ValueError(
            f"La consola web solo puede enlazarse a localhost (127.0.0.1/::1), no a '{host}'."
        )
    return normalized


def find_free_port(host: str = "127.0.0.1") -> int:
    """Reserve and return an available ephemeral TCP port on localhost."""
    safe_host = assert_loopback_host(host)
    family = socket.AF_INET6 if safe_host == "::1" else socket.AF_INET
    with socket.socket(family, socket.SOCK_STREAM) as sock:
        sock.bind((safe_host, 0))
        sock.listen(1)
        return int(sock.getsockname()[1])


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=32000)
    session_id: str = Field(default=DEFAULT_SESSION_ID, max_length=64)


class IdentityUpdateRequest(BaseModel):
    agent_name: str = Field(..., min_length=1, max_length=80)
    language: str = Field(default="es", min_length=2, max_length=16)
    master_name: str = Field(default="", max_length=120)
    form_of_address: str = Field(default="", max_length=60)
    master_role: str = Field(default="", max_length=160)
    master_projects: list[str] = Field(default_factory=list)
    master_preferences: str = Field(default="", max_length=1000)


class ConnectorsUpdateRequest(BaseModel):
    opencode_enabled: bool = False
    openrouter_enabled: bool = False
    claude_enabled: bool = False
    gemini_enabled: bool = False
    gemini_cli_enabled: bool = False
    openviking_enabled: bool = False
    external_data_warning: bool = True


class TuneRequest(BaseModel):
    apply: bool = False
    prefer_voice: bool = False


class VoiceUpdateRequest(BaseModel):
    voice_backend: str = Field(default="kokoro", pattern=r"^(kokoro|macos-say|espeak-ng)$")
    voice_id: str = Field(default="", max_length=120)
    stt_model: str = Field(default="small", max_length=40)
    language: str | None = Field(default=None, min_length=2, max_length=16)


def _is_allowed_request_host(request: Request) -> bool:
    raw_host = request.headers.get("host", "").strip()
    if not raw_host:
        return True
    parsed = urlparse(f"http://{raw_host}")
    hostname = (parsed.hostname or "").lower()
    # Allow Starlette TestClient's default host "testserver" in automated tests.
    return hostname in ALLOWED_LOOPBACK_HOSTS or hostname == "testserver"


def create_app(
    *,
    home: Path | None = None,
    session_token: str | None = None,
) -> FastAPI:
    """Create the local FastAPI web console application."""
    target_home = home or get_seyran_home()
    token = session_token or secrets.token_urlsafe(32)

    app = FastAPI(
        title="Seyran Local Web Console",
        version=__version__,
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )
    app.state.seyran_home = target_home
    app.state.session_token = token

    @app.middleware("http")
    async def local_security_middleware(request: Request, call_next):
        if not _is_allowed_request_host(request):
            return JSONResponse(
                status_code=403,
                content={"detail": "Host header not allowed (localhost only)."},
            )
        origin = request.headers.get("origin", "").strip()
        if origin:
            origin_host = (urlparse(origin).hostname or "").lower()
            if origin_host not in ALLOWED_LOOPBACK_HOSTS and origin_host != "testserver":
                return JSONResponse(
                    status_code=403,
                    content={"detail": "Cross-origin request blocked."},
                )
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Cache-Control"] = "no-store"
        return response

    def require_token(
        request: Request,
        x_seyran_token: str | None = Header(default=None, alias=TOKEN_HEADER_NAME),
    ) -> None:
        cookie_token = request.cookies.get(TOKEN_COOKIE_NAME)
        provided = x_seyran_token or cookie_token or ""
        if not secrets.compare_digest(provided, app.state.session_token):
            raise HTTPException(status_code=403, detail="Token de sesión local inválido o ausente.")

    @app.get("/", response_class=HTMLResponse)
    def index() -> HTMLResponse:
        html = _STATIC_INDEX.read_text(encoding="utf-8")
        rendered = html.replace("__SEYRAN_SESSION_TOKEN__", app.state.session_token)
        response = HTMLResponse(content=rendered)
        response.set_cookie(
            key=TOKEN_COOKIE_NAME,
            value=app.state.session_token,
            httponly=True,
            samesite="strict",
            path="/",
        )
        return response

    @app.get("/api/status", dependencies=[Depends(require_token)])
    def api_status() -> dict[str, Any]:
        h = app.state.seyran_home
        identity = load_identity(h)
        runtime = load_runtime(h)
        channels = load_channels(h)
        connectors = load_connectors(h)
        hw = detect_hardware(h)
        oj = inspect_openjarvis()
        ollama = check_ollama(runtime.ollama_host)
        return {
            "version": __version__,
            "home": str(h),
            "identity": identity.model_dump(),
            "system_prompt": render_system_prompt(identity),
            "runtime": runtime.model_dump(),
            "whatsapp": {
                "enabled": channels.enabled,
                "adapter": channels.adapter,
                "master_phone_configured": bool(channels.master_phone),
                "agent_phone_configured": bool(channels.agent_phone),
            },
            "connectors": connectors.model_dump(),
            "hardware": {
                "os": f"{hw.os_name} {hw.os_release}",
                "machine": hw.machine,
                "is_wsl": hw.is_wsl,
                "cpu": hw.cpu_brand,
                "cores": hw.cpu_cores_physical,
                "ram_total_gb": hw.ram_total_gb,
                "ram_available_gb": hw.ram_available_gb,
                "gpu": f"{hw.gpu.vendor} — {hw.gpu.name} ({hw.gpu.vram_gb:.1f} GB)",
                "disk_free_gb": hw.disk.free_gb,
            },
            "openjarvis": {
                "installed": oj.installed,
                "version": oj.version,
                "pinned_commit": oj.pinned_commit,
                "modules_loaded": len(oj.available_modules),
            },
            "ollama": {
                "reachable": ollama.reachable,
                "host": ollama.host,
                "models": ollama.models,
                "error": ollama.error,
            },
        }

    @app.get("/api/history", dependencies=[Depends(require_token)])
    def api_history(
        session_id: str = Query(default=DEFAULT_SESSION_ID),
        limit: int = Query(default=50, ge=1, le=200),
    ) -> dict[str, Any]:
        h = app.state.seyran_home
        try:
            entries = load_messages(session_id, limit=limit, home=h)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return {
            "session_id": session_id,
            "sessions": list_sessions(home=h),
            "messages": [
                {
                    "role": e.role,
                    "content": e.content,
                    "timestamp": e.timestamp,
                    "model": e.model,
                }
                for e in entries
            ],
        }

    @app.delete("/api/history/{session_id}", dependencies=[Depends(require_token)])
    def api_clear_history(session_id: str) -> dict[str, Any]:
        try:
            removed = clear_session(session_id, home=app.state.seyran_home)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return {"session_id": session_id, "cleared": removed}

    @app.post("/api/chat", dependencies=[Depends(require_token)])
    def api_chat(req: ChatRequest) -> dict[str, Any]:
        h = app.state.seyran_home
        identity = load_identity(h)
        runtime = load_runtime(h)
        try:
            past = load_messages(req.session_id, limit=20, home=h)
            messages = [{"role": e.role, "content": e.content} for e in past]
            messages.append({"role": "user", "content": req.message})
            append_message(req.session_id, "user", req.message, home=h)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        reply = chat_completion(messages, identity=identity, runtime=runtime)
        if reply.ok:
            append_message(req.session_id, "assistant", reply.content, model=reply.model, home=h)
        return {
            "ok": reply.ok,
            "content": reply.content,
            "model": reply.model,
            "host": reply.host,
            "error": reply.error,
            "session_id": req.session_id,
        }

    @app.post("/api/config/identity", dependencies=[Depends(require_token)])
    def api_update_identity(req: IdentityUpdateRequest) -> dict[str, Any]:
        h = app.state.seyran_home
        current = load_identity(h)
        updated = IdentityConfig(
            agent_name=req.agent_name.strip(),
            language=req.language.strip(),
            voice_backend=current.voice_backend,
            voice_id=current.voice_id,
            stt_backend=current.stt_backend,
            stt_model=current.stt_model,
            master=MasterContext(
                preferred_name=req.master_name.strip(),
                form_of_address=req.form_of_address.strip(),
                role=req.master_role.strip(),
                projects=[p.strip() for p in req.master_projects if p.strip()],
                preferences=req.master_preferences.strip(),
            ),
        )
        save_identity(updated, home=h)
        return {
            "ok": True,
            "identity": updated.model_dump(),
            "system_prompt": render_system_prompt(updated),
        }

    @app.get("/api/connectors", dependencies=[Depends(require_token)])
    def api_get_connectors() -> dict[str, Any]:
        return load_connectors(app.state.seyran_home).model_dump()

    @app.post("/api/connectors", dependencies=[Depends(require_token)])
    def api_update_connectors(req: ConnectorsUpdateRequest) -> dict[str, Any]:
        cfg = ConnectorsConfig(**req.model_dump())
        save_connectors(cfg, home=app.state.seyran_home)
        return {"ok": True, "connectors": cfg.model_dump()}

    @app.post("/api/tune", dependencies=[Depends(require_token)])
    def api_tune(req: TuneRequest) -> dict[str, Any]:
        h = app.state.seyran_home
        hw = detect_hardware(h)
        profile = recommend_profile(hw, prefer_voice=req.prefer_voice)
        applied = False
        if req.apply:
            apply_tuning(profile, home=h)
            applied = True
        return {
            "applied": applied,
            "profile": {
                "profile_id": profile.profile_id,
                "ollama_model": profile.ollama_model,
                "quantization": profile.quantization,
                "context_length": profile.context_length,
                "max_concurrency": profile.max_concurrency,
                "enable_voice_preload": profile.enable_voice_preload,
                "enable_extra_embeddings": profile.enable_extra_embeddings,
                "enable_concurrent_vision": profile.enable_concurrent_vision,
                "enable_background_workers": profile.enable_background_workers,
                "warnings": profile.warnings,
                "rationale": profile.rationale,
            },
        }

    @app.get("/api/voice", dependencies=[Depends(require_token)])
    def api_get_voice() -> dict[str, Any]:
        h = app.state.seyran_home
        identity = load_identity(h)
        caps = detect_voice_capabilities(identity.language)
        voices = list_voices(language=identity.language)
        return {
            "voice_backend": identity.voice_backend,
            "voice_id": identity.voice_id,
            "stt_model": identity.stt_model,
            "language": identity.language,
            "capabilities": {
                "kokoro_installed": caps.kokoro_installed,
                "faster_whisper_installed": caps.faster_whisper_installed,
                "espeak_ng_installed": caps.espeak_ng_installed,
                "macos_say_available": caps.macos_say_available,
                "notes": caps.notes,
            },
            "voices": [
                {
                    "voice_id": v.voice_id,
                    "backend": v.backend,
                    "language": v.language,
                    "available_now": v.available_now,
                    "description": v.description,
                }
                for v in voices
            ],
        }

    @app.post("/api/voice", dependencies=[Depends(require_token)])
    def api_update_voice(req: VoiceUpdateRequest) -> dict[str, Any]:
        h = app.state.seyran_home
        identity = load_identity(h)
        identity.voice_backend = req.voice_backend
        identity.voice_id = req.voice_id.strip()
        identity.stt_model = req.stt_model.strip()
        if req.language is not None:
            identity.language = req.language.strip()
        save_identity(identity, home=h)
        return {
            "ok": True,
            "voice_backend": identity.voice_backend,
            "voice_id": identity.voice_id,
            "stt_model": identity.stt_model,
            "language": identity.language,
        }

    return app


def run_console(
    *,
    host: str = "127.0.0.1",
    port: int = 0,
    open_browser: bool = False,
    home: Path | None = None,
) -> None:
    """Start the local web console server on a free loopback port."""
    safe_host = assert_loopback_host(host)
    chosen_port = port if port > 0 else find_free_port(safe_host)
    url_host = f"[{safe_host}]" if ":" in safe_host else safe_host
    url = f"http://{url_host}:{chosen_port}/"
    app = create_app(home=home)
    print(f"Seyran Web Console disponible en: {url}")
    print("Solo accesible en localhost (127.0.0.1). Presiona Ctrl+C para detener.")
    if open_browser:
        try:
            webbrowser.open(url)
        except Exception:
            pass
    uvicorn.run(app, host=safe_host, port=chosen_port, log_level="warning")

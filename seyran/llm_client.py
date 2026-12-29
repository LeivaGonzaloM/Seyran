"""Local-first Ollama HTTP client (never fabricates replies when offline)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any
from urllib.parse import urlparse

import httpx

from seyran.config import IdentityConfig, RuntimeConfig, render_system_prompt

_LOCAL_HOSTS = {"127.0.0.1", "localhost", "::1"}


@dataclass(frozen=True)
class OllamaStatus:
    """Availability status of the local Ollama inference endpoint."""

    reachable: bool
    host: str
    models: list[str] = field(default_factory=list)
    error: str | None = None


@dataclass(frozen=True)
class ChatReply:
    """Structured response from a chat turn."""

    ok: bool
    content: str
    model: str
    host: str
    error: str | None = None


def is_local_url(url: str) -> bool:
    """Return True if URL points to a loopback address."""
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()
    return host in _LOCAL_HOSTS


def check_ollama(
    host: str = "http://127.0.0.1:11434",
    *,
    timeout: float = 2.5,
    client: httpx.Client | None = None,
) -> OllamaStatus:
    """Query local Ollama /api/tags to list available models."""
    base = host.rstrip("/")
    url = f"{base}/api/tags"
    owns_client = client is None
    http = client or httpx.Client(timeout=timeout)
    try:
        resp = http.get(url, timeout=timeout)
        resp.raise_for_status()
        payload = resp.json()
        models = [
            str(item["name"])
            for item in payload.get("models", [])
            if isinstance(item, dict) and item.get("name")
        ]
        return OllamaStatus(reachable=True, host=base, models=models)
    except Exception as exc:
        return OllamaStatus(reachable=False, host=base, error=str(exc))
    finally:
        if owns_client:
            http.close()


def resolve_model(runtime: RuntimeConfig, available_models: list[str]) -> str:
    """Select the configured model, or fall back to the first installed local model."""
    if runtime.model and runtime.model != "auto":
        if not available_models or runtime.model in available_models:
            return runtime.model
        return available_models[0]
    if available_models:
        return available_models[0]
    return "qwen2.5:7b-instruct-q4_K_M"


def chat_completion(
    messages: list[dict[str, str]],
    *,
    identity: IdentityConfig,
    runtime: RuntimeConfig,
    timeout: float = 120.0,
    client: httpx.Client | None = None,
) -> ChatReply:
    """Send a chat completion request to the configured local Ollama instance."""
    host = runtime.ollama_host.rstrip("/")
    if not is_local_url(host):
        return ChatReply(
            ok=False,
            content="",
            model=runtime.model,
            host=host,
            error=(
                f"Seguridad local-first: el endpoint '{host}' no es localhost. "
                "Usa un conector externo explícito para enviar datos fuera del equipo."
            ),
        )

    owns_client = client is None
    http = client or httpx.Client(timeout=timeout)
    try:
        status = check_ollama(host, timeout=min(timeout, 3.0), client=http)
        if not status.reachable:
            return ChatReply(
                ok=False,
                content="",
                model=runtime.model,
                host=host,
                error=(
                    f"No se pudo conectar a Ollama en {host}. "
                    "Inicia Ollama (`ollama serve`) y asegúrate de tener un modelo local."
                ),
            )
        if not status.models:
            return ChatReply(
                ok=False,
                content="",
                model=runtime.model,
                host=host,
                error=(
                    f"Ollama está activo en {host} pero no tiene modelos descargados. "
                    f"Sugerencia: `ollama pull {resolve_model(runtime, [])}`."
                ),
            )

        selected_model = resolve_model(runtime, status.models)
        full_messages: list[dict[str, Any]] = [
            {"role": "system", "content": render_system_prompt(identity)},
            *messages,
        ]
        payload = {
            "model": selected_model,
            "messages": full_messages,
            "stream": False,
            "keep_alive": "30m",
            "options": {"num_ctx": runtime.context_length},
        }
        resp = http.post(f"{host}/api/chat", json=payload, timeout=timeout)
        resp.raise_for_status()
        data = resp.json()
        content = str((data.get("message") or {}).get("content", "")).strip()
        if not content:
            return ChatReply(
                ok=False,
                content="",
                model=selected_model,
                host=host,
                error="Ollama devolvió una respuesta vacía.",
            )
        return ChatReply(ok=True, content=content, model=selected_model, host=host)
    except Exception as exc:
        return ChatReply(
            ok=False,
            content="",
            model=runtime.model,
            host=host,
            error=f"Error al consultar Ollama: {exc}",
        )
    finally:
        if owns_client:
            http.close()

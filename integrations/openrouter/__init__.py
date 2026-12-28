"""On-demand OpenRouter OpenAI-compatible HTTP adapter."""

from __future__ import annotations

import os
from dataclasses import dataclass

import httpx

OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"


@dataclass(frozen=True)
class OpenRouterReply:
    ok: bool
    content: str = ""
    model: str = ""
    error: str | None = None


def is_configured() -> bool:
    return bool(os.environ.get("OPENROUTER_API_KEY", "").strip())


def chat_openrouter(
    messages: list[dict[str, str]],
    *,
    model: str = "openai/gpt-4o-mini",
    max_tokens: int = 1024,
    api_key: str | None = None,
    timeout: float = 30.0,
    client: httpx.Client | None = None,
) -> OpenRouterReply:
    key = (api_key if api_key is not None else os.environ.get("OPENROUTER_API_KEY", "")).strip()
    if not key:
        return OpenRouterReply(
            ok=False,
            model=model,
            error="Falta OPENROUTER_API_KEY en el entorno local.",
        )
    owns = client is None
    http = client or httpx.Client(timeout=timeout)
    try:
        resp = http.post(
            f"{OPENROUTER_BASE_URL}/chat/completions",
            headers={
                "Authorization": f"Bearer {key}",
                "Content-Type": "application/json",
            },
            json={"model": model, "messages": messages, "max_tokens": max_tokens},
            timeout=timeout,
        )
        resp.raise_for_status()
        data = resp.json()
        choices = data.get("choices") or []
        content = (
            str((choices[0].get("message") or {}).get("content", "")).strip() if choices else ""
        )
        return OpenRouterReply(ok=bool(content), content=content, model=model)
    except Exception as exc:
        return OpenRouterReply(ok=False, model=model, error=str(exc))
    finally:
        if owns:
            http.close()


__all__ = ["OPENROUTER_BASE_URL", "OpenRouterReply", "chat_openrouter", "is_configured"]

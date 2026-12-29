"""Real-time web search helper backed by ddgs (included with OpenJarvis).

All returned snippets are wrapped as untrusted external data to mitigate
prompt injection before being passed to any LLM.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from integrations.browser.policy import wrap_untrusted_web_content

_LIVE_QUERY_HINTS = re.compile(
    r"\b(hoy|ahora|actual|actualidad|reciente|noticias?|clima|tiempo|precio|"
    r"d[oó]lar|cotizaci[oó]n|resultado|2025|2026|2027|buscar?|busca|internet|web|"
    r"google|últim[oa]s?|latest|today|current|news|weather|price|search)\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class WebSearchHit:
    title: str
    url: str
    snippet: str


@dataclass(frozen=True)
class WebSearchResult:
    ok: bool
    query: str
    hits: list[WebSearchHit] = field(default_factory=list)
    wrapped_context: str = ""
    error: str | None = None


def should_search_web(text: str) -> bool:
    """Heuristic to decide whether a prompt benefits from live web search."""
    return bool(_LIVE_QUERY_HINTS.search(text or ""))


def search_web(query: str, *, max_results: int = 5) -> WebSearchResult:
    """Execute a live web search via ddgs without requiring any API key."""
    cleaned = query.strip()
    if not cleaned:
        return WebSearchResult(ok=False, query=query, error="Consulta de búsqueda vacía.")
    try:
        from ddgs import DDGS  # noqa: PLC0415

        with DDGS() as ddgs:
            raw = list(ddgs.text(cleaned, max_results=max_results))
    except Exception as exc:
        return WebSearchResult(ok=False, query=cleaned, error=str(exc))

    hits: list[WebSearchHit] = []
    lines: list[str] = []
    for idx, item in enumerate(raw, start=1):
        if not isinstance(item, dict):
            continue
        title = str(item.get("title", "")).strip()
        url = str(item.get("href", item.get("url", ""))).strip()
        body = str(item.get("body", item.get("snippet", ""))).strip()
        if not title and not body:
            continue
        hits.append(WebSearchHit(title=title, url=url, snippet=body))
        lines.append(f"[{idx}] {title}\nURL: {url}\nResumen: {body}")

    joined = "\n\n".join(lines) if lines else "Sin resultados."
    wrapped = wrap_untrusted_web_content(f"ddgs://search?q={cleaned}", joined, max_chars=8000)
    return WebSearchResult(
        ok=True,
        query=cleaned,
        hits=hits,
        wrapped_context=wrapped.wrapped_text,
    )


__all__ = ["WebSearchHit", "WebSearchResult", "search_web", "should_search_web"]

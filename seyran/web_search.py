"""Real-time web search helper backed by ddgs (included with OpenJarvis).

All returned snippets are wrapped as untrusted external data to mitigate
prompt injection before being passed to any LLM.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from integrations.browser.policy import wrap_untrusted_web_content

_LIVE_QUERY_HINTS = re.compile(
    r"\b(hoy|ahora|ma[nñ]ana|semana|actual|actualidad|reciente|noticias?|clima|"
    r"pron[oó]stico|tiempo|temperatura|grados?|lluvia|llover|llueve|tormenta|"
    r"viento|humedad|nublado|soleado|calor|fr[ií]o|precio|d[oó]lar|euro|peso|"
    r"bitcoin|btc|eth|cotizaci[oó]n|resultado|partido|horario|2025|2026|2027|"
    r"buscar?|busca|internet|web|google|[uú]ltim[oa]s?|latest|today|tomorrow|"
    r"current|news|weather|forecast|price|search)\b",
    re.IGNORECASE,
)

_WEATHER_QUERY_RE = re.compile(
    r"\b(clima|pron[oó]stico|tiempo|temperatura|lluvia|llover|llueve|tormenta|"
    r"humedad|viento|weather|forecast)\b",
    re.IGNORECASE,
)

_LOCATION_RE = re.compile(
    r"\b(?:en|de|para|in|for)\s+([A-Za-zÁÉÍÓÚÜÑáéíóúüñ0-9 ,.-]{2,60})",
    re.IGNORECASE,
)

_TRAILING_NOISE_RE = re.compile(
    r"\b(hoy|ahora|ma[nñ]ana|esta semana|este fin de semana|por favor|please|"
    r"today|tomorrow|now|en vivo|actual)\b.*$",
    re.IGNORECASE,
)

_WMO_ES = {
    0: "Despejado",
    1: "Mayormente despejado",
    2: "Parcialmente nublado",
    3: "Nublado",
    45: "Niebla",
    48: "Niebla con escarcha",
    51: "Llovizna ligera",
    53: "Llovizna moderada",
    55: "Llovizna intensa",
    61: "Lluvia ligera",
    63: "Lluvia moderada",
    65: "Lluvia fuerte",
    71: "Nieve ligera",
    73: "Nieve moderada",
    75: "Nieve intensa",
    80: "Chubascos ligeros",
    81: "Chubascos moderados",
    82: "Chubascos fuertes",
    95: "Tormenta eléctrica",
    96: "Tormenta con granizo ligero",
    99: "Tormenta con granizo fuerte",
}


def _extract_location(text: str) -> str | None:
    """Extract a city/region string from a weather prompt."""
    matches = _LOCATION_RE.findall(text or "")
    if not matches:
        return None
    raw = matches[-1].strip(" ?!.,;:")
    raw = _TRAILING_NOISE_RE.sub("", raw).strip(" ?!.,;:")
    return raw if len(raw) >= 2 else None


def fetch_weather_context(query: str) -> WebSearchResult | None:
    """Fetch live weather + 3-day forecast via Open-Meteo (free, no API key)."""
    if not _WEATHER_QUERY_RE.search(query or ""):
        return None
    location = _extract_location(query)
    if not location:
        return None

    import httpx  # noqa: PLC0415

    tokens = [t.strip() for t in re.split(r"[,\s]+", location) if t.strip()]
    if not tokens:
        return None
    hint_words = {t.lower() for t in tokens[1:]}
    candidates = [tokens[0]]
    if len(tokens) >= 2:
        candidates.insert(0, " ".join(tokens[:2]))

    try:
        with httpx.Client(timeout=8.0) as client:
            place: dict[str, object] | None = None
            for cand in candidates:
                resp = client.get(
                    "https://geocoding-api.open-meteo.com/v1/search",
                    params={"name": cand, "count": 6, "language": "es", "format": "json"},
                )
                if resp.status_code != 200:
                    continue
                results = resp.json().get("results") or []
                if not results:
                    continue
                # Prefer a result whose region/country matches extra tokens (e.g. "Chaco").
                if hint_words:
                    for item in results:
                        hay = " ".join(
                            str(item.get(k, "")).lower() for k in ("name", "admin1", "country")
                        )
                        if all(hw in hay for hw in hint_words):
                            place = item
                            break
                if place is None:
                    place = results[0]
                break

            if not place:
                return None

            lat = place["latitude"]
            lon = place["longitude"]
            display = ", ".join(
                str(place.get(k, "")).strip()
                for k in ("name", "admin1", "country")
                if str(place.get(k, "")).strip()
            )
            fc_resp = client.get(
                "https://api.open-meteo.com/v1/forecast",
                params={
                    "latitude": lat,
                    "longitude": lon,
                    "current": (
                        "temperature_2m,relative_humidity_2m,apparent_temperature,"
                        "precipitation,weather_code,wind_speed_10m"
                    ),
                    "daily": (
                        "weather_code,temperature_2m_max,temperature_2m_min,"
                        "precipitation_probability_max"
                    ),
                    "timezone": "auto",
                    "forecast_days": 3,
                },
            )
            if fc_resp.status_code != 200:
                return None
            fc = fc_resp.json()
    except Exception:
        return None

    cur = fc.get("current") or {}
    daily = fc.get("daily") or {}
    code = int(cur.get("weather_code", -1)) if cur.get("weather_code") is not None else -1
    cond = _WMO_ES.get(code, f"Código WMO {code}")
    lines = [
        f"Ubicación: {display}",
        f"Hora local reportada: {cur.get('time', 'actual')}",
        (
            f"Ahora: {cond}, temperatura {cur.get('temperature_2m')} °C "
            f"(sensación térmica {cur.get('apparent_temperature')} °C), "
            f"humedad {cur.get('relative_humidity_2m')}%, "
            f"precipitación {cur.get('precipitation')} mm, "
            f"viento {cur.get('wind_speed_10m')} km/h."
        ),
    ]
    dates = daily.get("time") or []
    t_max = daily.get("temperature_2m_max") or []
    t_min = daily.get("temperature_2m_min") or []
    p_prob = daily.get("precipitation_probability_max") or []
    w_codes = daily.get("weather_code") or []
    if dates:
        lines.append("Pronóstico próximos días:")
        for i, d in enumerate(dates[:3]):
            wc = int(w_codes[i]) if i < len(w_codes) and w_codes[i] is not None else -1
            d_cond = _WMO_ES.get(wc, "Variable")
            mx = t_max[i] if i < len(t_max) else "?"
            mn = t_min[i] if i < len(t_min) else "?"
            pp = p_prob[i] if i < len(p_prob) else "?"
            lines.append(f"- {d}: {d_cond}, mín {mn} °C / máx {mx} °C, prob. lluvia {pp}%.")

    summary = "\n".join(lines)
    url = f"https://open-meteo.com/en/docs#latitude={lat}&longitude={lon}"
    wrapped = wrap_untrusted_web_content(url, summary, max_chars=4000)
    return WebSearchResult(
        ok=True,
        query=location,
        hits=[WebSearchHit(title=f"Clima en tiempo real: {display}", url=url, snippet=summary)],
        wrapped_context=wrapped.wrapped_text,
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


__all__ = [
    "WebSearchHit",
    "WebSearchResult",
    "fetch_weather_context",
    "search_web",
    "should_search_web",
]

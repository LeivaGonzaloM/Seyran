"""Voice discovery catalog across Kokoro (via OpenJarvis) and OS fallbacks."""

from __future__ import annotations

import platform
import shutil
import subprocess
from dataclasses import dataclass

# Verified language prefixes matching openjarvis.speech.kokoro_tts._VOICE_PREFIX_TO_LANG
KOKORO_LANG_PREFIXES: dict[str, str] = {
    "es": "e",
    "en": "a",
    "en-us": "a",
    "en-gb": "b",
    "pt": "p",
    "pt-br": "p",
    "fr": "f",
    "it": "i",
    "ja": "j",
    "zh": "z",
    "hi": "h",
}

_CURATED_KOKORO_VOICES: list[tuple[str, str, str, str]] = [
    ("ef_dora", "es", "female", "Español (Kokoro)"),
    ("em_alex", "es", "male", "Español (Kokoro)"),
    ("em_santa", "es", "male", "Español (Kokoro)"),
    ("af_heart", "en-us", "female", "English US (Kokoro)"),
    ("af_bella", "en-us", "female", "English US (Kokoro)"),
    ("am_adam", "en-us", "male", "English US (Kokoro)"),
    ("bf_emma", "en-gb", "female", "English UK (Kokoro)"),
    ("bm_george", "en-gb", "male", "English UK (Kokoro)"),
    ("pf_dora", "pt-br", "female", "Português BR (Kokoro)"),
    ("pm_alex", "pt-br", "male", "Português BR (Kokoro)"),
    ("ff_siwis", "fr", "female", "Français (Kokoro)"),
    ("if_sara", "it", "female", "Italiano (Kokoro)"),
]


@dataclass(frozen=True)
class VoiceOption:
    """Selectable TTS voice metadata."""

    voice_id: str
    backend: str
    language: str
    gender: str
    description: str
    available_now: bool


def _detect_kokoro_runtime() -> tuple[bool, list[str]]:
    """Query OpenJarvis KokoroTTSBackend if installed."""
    try:
        from openjarvis.speech.kokoro_tts import KokoroTTSBackend  # noqa: PLC0415

        backend = KokoroTTSBackend()
        if not backend.health():
            return False, []
        voices = backend.available_voices()
        return True, list(voices)
    except Exception:
        return False, []


def _list_macos_say_voices(language_filter: str | None = None) -> list[VoiceOption]:
    if platform.system() != "Darwin" or not shutil.which("say"):
        return []
    try:
        proc = subprocess.run(
            ["say", "-v", "?"],
            capture_output=True,
            text=True,
            timeout=5.0,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return []
    if proc.returncode != 0:
        return []

    lang_prefix = (language_filter or "").lower().split("-")[0]
    options: list[VoiceOption] = []
    for line in proc.stdout.splitlines():
        parts = line.strip().split()
        if len(parts) < 2:
            continue
        # Lines look like: "Monica              es_ES    # Hola, me llamo Mónica."
        locale = ""
        name_parts: list[str] = []
        for token in parts:
            if "_" in token and len(token) == 5 and token[2] == "_":
                locale = token.replace("_", "-").lower()
                break
            name_parts.append(token)
        if not locale or not name_parts:
            continue
        if lang_prefix and not locale.startswith(lang_prefix):
            continue
        voice_name = " ".join(name_parts)
        options.append(
            VoiceOption(
                voice_id=voice_name,
                backend="macos-say",
                language=locale,
                gender="unknown",
                description=f"Voz local macOS ({locale})",
                available_now=True,
            )
        )
    return options


def _list_espeak_voices(language_filter: str | None = None) -> list[VoiceOption]:
    if not shutil.which("espeak-ng"):
        return []
    try:
        proc = subprocess.run(
            ["espeak-ng", "--voices"],
            capture_output=True,
            text=True,
            timeout=5.0,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return []
    if proc.returncode != 0:
        return []
    lang_prefix = (language_filter or "").lower().split("-")[0]
    options: list[VoiceOption] = []
    for line in proc.stdout.splitlines()[1:]:
        cols = line.split()
        if len(cols) < 4:
            continue
        lang_code = cols[1].lower()
        name = cols[3]
        if lang_prefix and not lang_code.startswith(lang_prefix):
            continue
        options.append(
            VoiceOption(
                voice_id=lang_code,
                backend="espeak-ng",
                language=lang_code,
                gender="unknown",
                description=f"Fallback espeak-ng ({name})",
                available_now=True,
            )
        )
    return options


def default_voice_for_language(language: str, backend: str = "kokoro") -> str:
    """Choose a sensible default voice ID for the configured language."""
    norm = language.strip().lower()
    base = norm.split("-")[0]
    if backend == "kokoro":
        for vid, lang, _gender, _desc in _CURATED_KOKORO_VOICES:
            if lang == norm or lang.split("-")[0] == base:
                return vid
        return "af_heart"
    if backend == "macos-say":
        voices = _list_macos_say_voices(base)
        if voices:
            return voices[0].voice_id
    if backend == "espeak-ng":
        voices = _list_espeak_voices(base)
        if voices:
            return voices[0].voice_id
        return base or "en"
    return ""


def list_voices(
    *,
    language: str | None = None,
    include_fallbacks: bool = True,
) -> list[VoiceOption]:
    """List Kokoro voices (via OpenJarvis when available) plus local fallbacks."""
    kokoro_ready, runtime_voices = _detect_kokoro_runtime()
    lang_prefix = (language or "").strip().lower().split("-")[0]
    seen: set[tuple[str, str]] = set()
    results: list[VoiceOption] = []

    for vid, lang, gender, desc in _CURATED_KOKORO_VOICES:
        if lang_prefix and not lang.startswith(lang_prefix):
            continue
        results.append(
            VoiceOption(
                voice_id=vid,
                backend="kokoro",
                language=lang,
                gender=gender,
                description=desc,
                available_now=kokoro_ready,
            )
        )
        seen.add(("kokoro", vid))

    for vid in runtime_voices:
        if ("kokoro", vid) in seen:
            continue
        prefix = vid[:1].lower()
        inferred_lang = next(
            (k for k, p in KOKORO_LANG_PREFIXES.items() if p == prefix and len(k) == 2),
            "unknown",
        )
        if lang_prefix and inferred_lang != lang_prefix:
            continue
        results.append(
            VoiceOption(
                voice_id=vid,
                backend="kokoro",
                language=inferred_lang,
                gender="unknown",
                description="Voz Kokoro detectada en OpenJarvis",
                available_now=True,
            )
        )

    if include_fallbacks:
        results.extend(_list_macos_say_voices(language))
        results.extend(_list_espeak_voices(language))

    return results

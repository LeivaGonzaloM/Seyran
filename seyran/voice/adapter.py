"""STT (faster-whisper) and TTS (Kokoro) adapter over OpenJarvis with fallbacks."""

from __future__ import annotations

import importlib.util
import platform
import shutil
import subprocess
import tempfile
import wave
from dataclasses import dataclass, field
from pathlib import Path

from seyran.config import IdentityConfig
from seyran.voice.catalog import default_voice_for_language


@dataclass(frozen=True)
class VoiceCapabilities:
    """Detected availability of local STT/TTS engines and OS fallbacks."""

    kokoro_installed: bool
    faster_whisper_installed: bool
    espeak_ng_installed: bool
    ffmpeg_installed: bool
    macos_say_available: bool
    openjarvis_speech_loaded: bool
    openjarvis_tts_loaded: bool
    notes: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class SpeechTestResult:
    """Result of a local TTS synthesis check."""

    ok: bool
    backend_used: str
    voice_id: str
    language: str
    audio_bytes_len: int = 0
    duration_seconds: float = 0.0
    output_path: str = ""
    fallback_used: bool = False
    warnings: list[str] = field(default_factory=list)
    error: str | None = None


@dataclass(frozen=True)
class TranscriptionOutcome:
    """Result of local STT transcription via OpenJarvis faster-whisper."""

    ok: bool
    text: str = ""
    language: str = ""
    backend_used: str = "faster-whisper"
    error: str | None = None


def _module_exists(name: str) -> bool:
    try:
        return importlib.util.find_spec(name) is not None
    except (ImportError, ValueError):
        return False


def detect_voice_capabilities(language: str = "es") -> VoiceCapabilities:
    """Inspect local STT/TTS packages and system helpers without loading models."""
    kokoro_ok = _module_exists("kokoro")
    fw_ok = _module_exists("faster_whisper")
    espeak_ok = shutil.which("espeak-ng") is not None
    ffmpeg_ok = shutil.which("ffmpeg") is not None
    say_ok = platform.system() == "Darwin" and shutil.which("say") is not None
    oj_speech = _module_exists("openjarvis.speech.faster_whisper")
    oj_tts = _module_exists("openjarvis.speech.kokoro_tts")

    notes: list[str] = []
    if not kokoro_ok:
        notes.append("Kokoro no está instalado. Instala con: uv sync --extra voice")
    if not espeak_ok:
        notes.append(
            "espeak-ng no está en PATH: Kokoro lo necesita para palabras fuera de diccionario "
            "(especialmente en español). En macOS: brew install espeak-ng."
        )
    if not fw_ok:
        notes.append("faster-whisper no está instalado. Instala con: uv sync --extra voice")
    if language.lower().startswith("es") and not espeak_ok and not say_ok:
        notes.append("Sin espeak-ng ni voz nativa macOS para fallback en español.")
    return VoiceCapabilities(
        kokoro_installed=kokoro_ok,
        faster_whisper_installed=fw_ok,
        espeak_ng_installed=espeak_ok,
        ffmpeg_installed=ffmpeg_ok,
        macos_say_available=say_ok,
        openjarvis_speech_loaded=oj_speech,
        openjarvis_tts_loaded=oj_tts,
        notes=notes,
    )


def _wav_duration(path: Path) -> float:
    try:
        with wave.open(str(path), "rb") as wf:
            frames = wf.getnframes()
            rate = wf.getframerate()
            return round(frames / float(rate), 2) if rate else 0.0
    except Exception:
        return 0.0


def _try_kokoro(
    text: str,
    *,
    voice_id: str,
    language: str,
    output_path: Path | None,
) -> SpeechTestResult:
    try:
        from openjarvis.speech.kokoro_tts import KokoroTTSBackend  # noqa: PLC0415
    except Exception as exc:
        return SpeechTestResult(
            ok=False,
            backend_used="kokoro",
            voice_id=voice_id,
            language=language,
            error=f"OpenJarvis KokoroTTSBackend no disponible: {exc}",
        )

    backend = KokoroTTSBackend()
    if not backend.health():
        return SpeechTestResult(
            ok=False,
            backend_used="kokoro",
            voice_id=voice_id,
            language=language,
            error="Kokoro no está instalado o no pasó health check.",
        )

    chosen_voice = voice_id or default_voice_for_language(language, "kokoro")
    warnings: list[str] = []
    if not shutil.which("espeak-ng"):
        warnings.append(
            "espeak-ng no detectado; la pronunciación de palabras fuera de "
            "diccionario puede degradarse."
        )
    try:
        result = backend.synthesize(text, voice_id=chosen_voice, output_format="wav")
    except Exception as exc:
        return SpeechTestResult(
            ok=False,
            backend_used="kokoro",
            voice_id=chosen_voice,
            language=language,
            warnings=warnings,
            error=f"Error al sintetizar con Kokoro: {exc}",
        )

    saved = ""
    if output_path is not None:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_bytes(result.audio)
        saved = str(output_path)

    return SpeechTestResult(
        ok=True,
        backend_used="kokoro",
        voice_id=chosen_voice,
        language=language,
        audio_bytes_len=len(result.audio),
        duration_seconds=result.duration_seconds,
        output_path=saved,
        fallback_used=False,
        warnings=warnings,
    )


def _try_macos_say(
    text: str,
    *,
    voice_id: str,
    language: str,
    output_path: Path | None,
) -> SpeechTestResult:
    if platform.system() != "Darwin" or not shutil.which("say"):
        return SpeechTestResult(
            ok=False,
            backend_used="macos-say",
            voice_id=voice_id,
            language=language,
            error="El comando 'say' de macOS no está disponible.",
        )
    chosen_voice = voice_id or default_voice_for_language(language, "macos-say")
    tmp_created = False
    target = output_path
    if target is None:
        tmp = tempfile.NamedTemporaryFile(suffix=".aiff", delete=False)
        target = Path(tmp.name)
        tmp.close()
        tmp_created = True
    try:
        cmd = ["say", "-o", str(target)]
        if chosen_voice:
            cmd.extend(["-v", chosen_voice])
        cmd.append(text)
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=20.0, check=False)
        if proc.returncode != 0 or not target.is_file() or target.stat().st_size == 0:
            return SpeechTestResult(
                ok=False,
                backend_used="macos-say",
                voice_id=chosen_voice,
                language=language,
                error=proc.stderr.strip() or "say no generó audio.",
            )
        size = target.stat().st_size
        duration = _wav_duration(target)
        saved = str(target) if not tmp_created else ""
        return SpeechTestResult(
            ok=True,
            backend_used="macos-say",
            voice_id=chosen_voice or "default",
            language=language,
            audio_bytes_len=size,
            duration_seconds=duration,
            output_path=saved,
            fallback_used=True,
        )
    except Exception as exc:
        return SpeechTestResult(
            ok=False,
            backend_used="macos-say",
            voice_id=chosen_voice,
            language=language,
            error=str(exc),
        )
    finally:
        if tmp_created and target.exists():
            try:
                target.unlink()
            except OSError:
                pass


def _try_espeak(
    text: str,
    *,
    voice_id: str,
    language: str,
    output_path: Path | None,
) -> SpeechTestResult:
    if not shutil.which("espeak-ng"):
        return SpeechTestResult(
            ok=False,
            backend_used="espeak-ng",
            voice_id=voice_id,
            language=language,
            error="espeak-ng no está instalado.",
        )
    lang_voice = voice_id or default_voice_for_language(language, "espeak-ng")
    tmp_created = False
    target = output_path
    if target is None:
        tmp = tempfile.NamedTemporaryFile(suffix=".wav", delete=False)
        target = Path(tmp.name)
        tmp.close()
        tmp_created = True
    try:
        cmd = ["espeak-ng", "-v", lang_voice, "-w", str(target), text]
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=15.0, check=False)
        if proc.returncode != 0 or not target.is_file() or target.stat().st_size == 0:
            return SpeechTestResult(
                ok=False,
                backend_used="espeak-ng",
                voice_id=lang_voice,
                language=language,
                error=proc.stderr.strip() or "espeak-ng no generó audio.",
            )
        return SpeechTestResult(
            ok=True,
            backend_used="espeak-ng",
            voice_id=lang_voice,
            language=language,
            audio_bytes_len=target.stat().st_size,
            duration_seconds=_wav_duration(target),
            output_path=str(target) if not tmp_created else "",
            fallback_used=True,
        )
    except Exception as exc:
        return SpeechTestResult(
            ok=False,
            backend_used="espeak-ng",
            voice_id=lang_voice,
            language=language,
            error=str(exc),
        )
    finally:
        if tmp_created and target.exists():
            try:
                target.unlink()
            except OSError:
                pass


def synthesize_speech(
    text: str,
    *,
    identity: IdentityConfig,
    output_path: Path | None = None,
    allow_fallback: bool = True,
) -> SpeechTestResult:
    """Synthesize speech using configured backend, falling back cleanly if allowed."""
    backend = (identity.voice_backend or "kokoro").lower()
    lang = identity.language or "es"
    voice_id = identity.voice_id

    if backend == "macos-say":
        return _try_macos_say(text, voice_id=voice_id, language=lang, output_path=output_path)
    if backend == "espeak-ng":
        return _try_espeak(text, voice_id=voice_id, language=lang, output_path=output_path)

    primary = _try_kokoro(text, voice_id=voice_id, language=lang, output_path=output_path)
    if primary.ok or not allow_fallback:
        return primary

    fallback_warnings = [f"Kokoro no disponible ({primary.error}); intentando fallback local."]
    for attempt_fn in (_try_macos_say, _try_espeak):
        fallback = attempt_fn(text, voice_id="", language=lang, output_path=output_path)
        if fallback.ok:
            return SpeechTestResult(
                ok=True,
                backend_used=fallback.backend_used,
                voice_id=fallback.voice_id,
                language=lang,
                audio_bytes_len=fallback.audio_bytes_len,
                duration_seconds=fallback.duration_seconds,
                output_path=fallback.output_path,
                fallback_used=True,
                warnings=fallback_warnings + fallback.warnings,
            )

    return SpeechTestResult(
        ok=False,
        backend_used=backend,
        voice_id=voice_id,
        language=lang,
        warnings=fallback_warnings,
        error="Ningún backend TTS local (Kokoro, macOS say, espeak-ng) está disponible.",
    )


def transcribe_audio(
    audio_bytes: bytes,
    *,
    identity: IdentityConfig,
    audio_format: str = "wav",
    device: str = "auto",
) -> TranscriptionOutcome:
    """Transcribe audio bytes lazily via OpenJarvis FasterWhisperBackend."""
    try:
        from openjarvis.speech.faster_whisper import FasterWhisperBackend  # noqa: PLC0415
    except Exception as exc:
        return TranscriptionOutcome(
            ok=False,
            error=f"OpenJarvis FasterWhisperBackend no disponible: {exc}",
        )
    try:
        backend = FasterWhisperBackend(
            model_size=identity.stt_model or "small",
            device=device,
            compute_type="int8",
        )
        res = backend.transcribe(
            audio_bytes,
            format=audio_format,
            language=(identity.language or "es").split("-")[0],
        )
        return TranscriptionOutcome(
            ok=True,
            text=str(getattr(res, "text", "")).strip(),
            language=str(getattr(res, "language", identity.language)),
            backend_used="faster-whisper",
        )
    except Exception as exc:
        return TranscriptionOutcome(ok=False, error=str(exc))

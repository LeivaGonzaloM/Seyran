"""Voice subsystem layered on OpenJarvis speech/TTS with clean offline fallbacks."""

from seyran.voice.adapter import (
    SpeechTestResult,
    TranscriptionOutcome,
    VoiceCapabilities,
    detect_voice_capabilities,
    synthesize_speech,
    transcribe_audio,
)
from seyran.voice.catalog import (
    VoiceOption,
    default_voice_for_language,
    list_voices,
)

__all__ = [
    "SpeechTestResult",
    "TranscriptionOutcome",
    "VoiceCapabilities",
    "VoiceOption",
    "default_voice_for_language",
    "detect_voice_capabilities",
    "list_voices",
    "synthesize_speech",
    "transcribe_audio",
]

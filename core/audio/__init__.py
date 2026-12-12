"""Audio package exports and active TTS factory."""

from __future__ import annotations

from core.scripts import config
from core.audio.arbotts_engine import ArboTTSEngine
from core.audio.audio_router import AudioRouter, find_preferred_output_device
from core.audio.f5_tts_engine import F5TTSEngine
from core.audio.fish_speech_engine import FishSpeechEngine
from core.audio.phrase_cache import AudioPhraseCache
from core.audio.piper_engine import PiperTTSEngine
from core.audio.text_chunker import AdaptiveTextChunker
from core.audio.tts_base import TTSEngineBase
from core.audio.xtts_engine import XTTSEngine


def create_tts_engine(engine_name: str) -> TTSEngineBase:
    """Instantiate the configured TTS engine cleanly without scattered fallback logic."""
    mapping: dict[str, type[TTSEngineBase]] = {
        "f5_tts": F5TTSEngine,
        "arbotts_nina": ArboTTSEngine,
        "fish_speech": FishSpeechEngine,
        "piper": PiperTTSEngine,
        "xtts": XTTSEngine,
    }
    cls = mapping.get(engine_name)
    if cls is None:
        raise ValueError(f"Unsupported TTS engine '{engine_name}' (allowed: {list(mapping)})")
    return cls()


__all__ = [
    "AdaptiveTextChunker",
    "AudioPhraseCache",
    "AudioRouter",
    "F5TTSEngine",
    "FishSpeechEngine",
    "PiperTTSEngine",
    "TTSEngineBase",
    "XTTSEngine",
    "create_tts_engine",
    "find_preferred_output_device",
]

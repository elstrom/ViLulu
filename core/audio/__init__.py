"""Audio package exports and active TTS factory."""

from __future__ import annotations

import config
from src.audio.audio_router import AudioRouter, find_preferred_output_device
from src.audio.f5_tts_engine import F5TTSEngine
from src.audio.phrase_cache import AudioPhraseCache
from src.audio.piper_engine import PiperTTSEngine
from src.audio.text_chunker import AdaptiveTextChunker
from src.audio.tts_base import TTSEngineBase
from src.audio.xtts_engine import XTTSEngine


def create_tts_engine(engine_name: str) -> TTSEngineBase:
    """Instantiate the configured TTS engine cleanly without scattered fallback logic."""
    mapping: dict[str, type[TTSEngineBase]] = {
        "f5_tts": F5TTSEngine,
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
    "PiperTTSEngine",
    "TTSEngineBase",
    "XTTSEngine",
    "create_tts_engine",
    "find_preferred_output_device",
]

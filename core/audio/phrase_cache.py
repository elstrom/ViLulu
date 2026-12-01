"""Layer 2 Cache: Pre-rendered 0 ms Audio Phrase Cache and humming latency bridge."""

from __future__ import annotations

import json
import random
from pathlib import Path

import numpy as np

from core.audio.tts_base import TTSEngineBase
from core.rag.ingest import load_faq_items
from core.scripts import config
from core.telemetry.logger import get_logger

_log = get_logger("audio.phrase_cache")


def build_bridge_hum_pcm(notes_hz: tuple[float, ...] | None = None, pitch_scale: float = 1.0) -> bytes:
    """Synthesize a soft melodic humming (senandung) PCM clip for LLM/tool latency."""
    sr = config.AUDIO_SAMPLE_RATE
    pattern = notes_hz or random.choice(config.AUDIO_BRIDGE_HUM_PATTERNS)
    note_samples = max(1, int(round(sr * config.AUDIO_BRIDGE_HUM_NOTE_SECONDS)))
    gap_samples = max(0, int(round(sr * config.AUDIO_BRIDGE_HUM_GAP_SECONDS)))
    fade_samples = max(1, int(round(note_samples * 0.18)))

    envelope = np.ones(note_samples, dtype=np.float32)
    envelope[:fade_samples] = np.linspace(0.0, 1.0, fade_samples, dtype=np.float32)
    envelope[-fade_samples:] = np.linspace(1.0, 0.0, fade_samples, dtype=np.float32)

    t = np.arange(note_samples, dtype=np.float32) / float(sr)
    vibrato = 1.0 + config.AUDIO_BRIDGE_HUM_VIBRATO_DEPTH * np.sin(
        2.0 * np.pi * config.AUDIO_BRIDGE_HUM_VIBRATO_HZ * t
    )

    chunks: list[np.ndarray] = []
    gap = np.zeros(gap_samples, dtype=np.float32)
    for freq in pattern:
        phase = 2.0 * np.pi * (freq * pitch_scale) * np.cumsum(vibrato) / float(sr)
        # Warm closed-mouth vocal hum harmonics (fundamental + soft 2nd & 3rd harmonics)
        wave = (
            0.72 * np.sin(phase)
            + 0.22 * np.sin(2.0 * phase)
            + 0.06 * np.sin(3.0 * phase)
        )
        chunks.append((wave * envelope * config.AUDIO_BRIDGE_HUM_AMPLITUDE).astype(np.float32))
        if gap_samples > 0:
            chunks.append(gap)

    audio = np.concatenate(chunks) if chunks else np.zeros(0, dtype=np.float32)
    pcm = np.clip(audio * 32767.0, -32768.0, 32767.0).astype(np.int16)
    return pcm.tobytes()


class AudioPhraseCache:
    """Loads pre-rendered PCM clips and holds zero-latency humming audio in RAM."""

    def __init__(self) -> None:
        self._clips: dict[str, bytes] = {}
        self._hum_pcm: bytes = build_bridge_hum_pcm()

    def _expected_phrases(self) -> dict[str, str]:
        phrases = dict(config.AUDIO_PHRASE_CACHE)
        if config.FAQ_FILE_PATH.exists():
            for faq in load_faq_items(config.FAQ_FILE_PATH):
                phrases[f"faq_{faq.id}"] = faq.answer
        return phrases

    def load_from_disk(self) -> int:
        """Load cached .pcm files from config.AUDIO_CACHE_DIR into RAM."""
        self._clips.clear()
        self._hum_pcm = build_bridge_hum_pcm()
        if not config.AUDIO_CACHE_DIR.exists():
            return 0
        expected = self._expected_phrases()
        for key in expected:
            pcm_path = config.AUDIO_CACHE_DIR / f"{key}.pcm"
            if pcm_path.exists():
                self._clips[key] = pcm_path.read_bytes()
        _log.info("Loaded %d/%d pre-rendered audio phrases into RAM", len(self._clips), len(expected))
        return len(self._clips)

    def get_pcm(self, key: str) -> bytes | None:
        """Retrieve raw PCM audio clip from RAM in < 0.1 ms, or None if not warmed."""
        return self._clips.get(key)

    def get_bridge_hum_pcm(self) -> bytes:
        """Return a randomized melodic humming (senandung) PCM for latency gaps."""
        return build_bridge_hum_pcm(
            notes_hz=random.choice(config.AUDIO_BRIDGE_HUM_PATTERNS),
            pitch_scale=random.uniform(0.96, 1.05),
        )

    async def warm_all(self, engine: TTSEngineBase) -> dict[str, int]:
        """Synthesize and persist all phrases in config.AUDIO_PHRASE_CACHE plus FAQ answers."""
        config.AUDIO_CACHE_DIR.mkdir(parents=True, exist_ok=True)
        manifest: dict[str, dict[str, str | int]] = {}
        sizes: dict[str, int] = {}
        for key, phrase_text in self._expected_phrases().items():
            pcm = await engine.synthesize_pcm(phrase_text)
            out_path: Path = config.AUDIO_CACHE_DIR / f"{key}.pcm"
            out_path.write_bytes(pcm)
            self._clips[key] = pcm
            sizes[key] = len(pcm)
            manifest[key] = {
                "text": phrase_text,
                "pcm_bytes": len(pcm),
                "sample_rate": config.AUDIO_SAMPLE_RATE,
                "engine": engine.name,
            }
        config.AUDIO_CACHE_MANIFEST_PATH.write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        _log.info("Warmed %d audio phrases into %s", len(sizes), config.AUDIO_CACHE_DIR)
        return sizes

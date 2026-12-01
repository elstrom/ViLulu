"""Layer 2 Cache: Pre-rendered 0 ms Audio Phrase Cache for greetings and bridge fillers."""

from __future__ import annotations

import json
from pathlib import Path

from core.scripts import config
from core.audio.tts_base import TTSEngineBase
from core.rag.ingest import load_faq_items
from core.telemetry.logger import get_logger

_log = get_logger("audio.phrase_cache")


class AudioPhraseCache:
    """Loads pre-rendered PCM clips into RAM for zero-latency filler/welcome/FAQ playback."""

    def __init__(self) -> None:
        self._clips: dict[str, bytes] = {}

    def _expected_phrases(self) -> dict[str, str]:
        phrases = dict(config.AUDIO_PHRASE_CACHE)
        if config.FAQ_FILE_PATH.exists():
            for faq in load_faq_items(config.FAQ_FILE_PATH):
                phrases[f"faq_{faq.id}"] = faq.answer
        return phrases

    def load_from_disk(self) -> int:
        """Load cached .pcm files from config.AUDIO_CACHE_DIR into RAM."""
        self._clips.clear()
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

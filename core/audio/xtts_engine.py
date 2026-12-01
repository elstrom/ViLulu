"""Coqui XTTS v2 streaming HTTP adapter for custom cloned Lulu voice."""

from __future__ import annotations

import httpx

from core.scripts import config
from core.audio.tts_base import TTSEngineBase, decode_audio_bytes_to_pcm


class XTTSEngine(TTSEngineBase):
    """Streaming client for local Coqui XTTS v2 voice-cloning server."""

    name = "xtts"

    def __init__(self) -> None:
        self._client = httpx.AsyncClient(timeout=config.TTS_CHUNK_TIMEOUT_MS / 1000.0)

    async def aclose(self) -> None:
        await self._client.aclose()

    async def synthesize_pcm(self, text: str) -> bytes:
        """Request WAV/PCM stream from XTTS local server and normalize to PCM int16."""
        clean = text.strip()
        if not clean:
            return b""
        payload = {
            "text": clean,
            "language": "id",
            "speaker_wav": config.XTTS_SPEAKER_WAV,
        }
        resp = await self._client.post(config.XTTS_API_URL, json=payload)
        resp.raise_for_status()
        return await decode_audio_bytes_to_pcm(resp.content, input_format="wav")

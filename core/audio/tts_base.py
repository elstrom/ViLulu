"""Abstract TTS interface and in-memory PCM decoding helper."""

from __future__ import annotations

import asyncio
import subprocess
from abc import ABC, abstractmethod
from collections.abc import AsyncIterator

import imageio_ffmpeg

from core.scripts import config
async def decode_audio_bytes_to_pcm(raw_bytes: bytes, input_format: str) -> bytes:
    """Decode compressed audio bytes (e.g. mp3/wav) into raw int16 mono PCM via ffmpeg pipe."""
    if not raw_bytes:
        return b""
    ffmpeg_exe = imageio_ffmpeg.get_ffmpeg_exe()
    cmd = [
        ffmpeg_exe,
        "-hide_banner",
        "-loglevel",
        "error",
        "-f",
        input_format,
        "-i",
        "pipe:0",
        "-f",
        "s16le",
        "-acodec",
        "pcm_s16le",
        "-ac",
        str(config.AUDIO_CHANNELS),
        "-ar",
        str(config.AUDIO_SAMPLE_RATE),
        "pipe:1",
    ]

    def _run_ffmpeg() -> bytes:
        proc = subprocess.run(
            cmd,
            input=raw_bytes,
            capture_output=True,
            check=True,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        return proc.stdout

    return await asyncio.to_thread(_run_ffmpeg)


class TTSEngineBase(ABC):
    """Base contract for swappable streaming TTS backends (Edge-TTS, Piper, XTTS)."""

    name: str

    @abstractmethod
    async def synthesize_pcm(self, text: str) -> bytes:
        """Synthesize text into mono int16 PCM audio bytes at config.AUDIO_SAMPLE_RATE."""

    async def stream_pcm(self, text: str) -> AsyncIterator[bytes]:
        """Yield mono int16 PCM chunks as early as available (defaults to single-shot)."""
        pcm = await self.synthesize_pcm(text)
        if pcm:
            yield pcm

    async def warm_up(self) -> None:
        """Optional pre-warm hook executed at startup."""
        return None

    async def aclose(self) -> None:
        """Optional resource cleanup hook."""
        return None

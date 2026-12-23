"""Local offline Piper ONNX TTS engine adapter."""

from __future__ import annotations

import asyncio
import subprocess
from pathlib import Path

from core.scripts import config
from core.audio.tts_base import TTSEngineBase


class PiperTTSEngine(TTSEngineBase):
    """Subprocess-piped ultra-low-latency local Piper VITS/ONNX TTS backend."""

    name = "piper"

    async def synthesize_pcm(self, text: str) -> bytes:
        """Invoke Piper binary outputting raw PCM bytes at AUDIO_SAMPLE_RATE."""
        clean = text.strip()
        if not clean:
            return b""
        bin_path = Path(config.PIPER_BINARY_PATH)
        model_path = Path(config.PIPER_MODEL_PATH)
        if not config.PIPER_BINARY_PATH or not bin_path.exists():
            raise FileNotFoundError(f"Piper binary not configured or missing: {config.PIPER_BINARY_PATH}")
        if not config.PIPER_MODEL_PATH or not model_path.exists():
            raise FileNotFoundError(f"Piper ONNX model not configured or missing: {config.PIPER_MODEL_PATH}")

        def _run_piper() -> bytes:
            proc = subprocess.run(
                [str(bin_path), "--model", str(model_path), "--output-raw"],
                input=clean.encode("utf-8"),
                capture_output=True,
                check=True,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            return proc.stdout

        return await asyncio.to_thread(_run_piper)

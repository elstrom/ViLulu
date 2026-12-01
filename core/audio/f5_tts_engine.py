"""Local GPU F5-TTS Indonesian fine-tuned voice synthesis engine."""

from __future__ import annotations

import asyncio
import contextlib
import io
from typing import Any

import numpy as np

from core.scripts import config
from core.audio.text_sanitizer import sanitize_for_tts
from core.audio.tts_base import TTSEngineBase
from core.telemetry.logger import get_logger

_log = get_logger("audio.f5_tts")


class F5TTSEngine(TTSEngineBase):
    """Local CUDA F5-TTS engine using Eempostor/F5-TTS-INDO-FINETUNE-V2."""

    name = "f5_tts"

    def __init__(self) -> None:
        self._model: Any = None
        self._lock = asyncio.Lock()

    async def _ensure_reference_audio(self) -> None:
        """Verify that the F5-TTS reference audio file exists."""
        if not config.F5_TTS_REF_AUDIO_PATH.exists():
            raise FileNotFoundError(
                f"Reference audio F5-TTS tidak ditemukan: {config.F5_TTS_REF_AUDIO_PATH}"
            )

    def _load_model_sync(self) -> Any:
        import soundfile as sf
        import torch
        import torchaudio

        def _sf_load(uri: Any, *args: Any, **kwargs: Any) -> tuple[torch.Tensor, int]:
            data, sr = sf.read(str(uri), dtype="float32", always_2d=True)
            return torch.from_numpy(data.T.copy()), sr

        torchaudio.load = _sf_load
        from f5_tts.api import F5TTS

        return F5TTS(
            model=config.F5_TTS_MODEL_NAME,
            ckpt_file=str(config.F5_TTS_CKPT_PATH),
            vocab_file=str(config.F5_TTS_VOCAB_PATH),
        )

    async def warm_up(self) -> None:
        """Load F5-TTS checkpoint into GPU VRAM and ensure reference WAV exists."""
        async with self._lock:
            await self._ensure_reference_audio()
            if self._model is None:
                self._model = await asyncio.to_thread(self._load_model_sync)
                _log.info("F5TTSEngine warmed up on %s", getattr(self._model, "device", "unknown"))

    async def synthesize_pcm(self, text: str) -> bytes:
        """Synthesize text with F5-TTS and return 24kHz mono int16 PCM bytes."""
        clean = sanitize_for_tts(text)
        if not clean:
            return b""
        if self._model is None:
            await self.warm_up()

        def _infer_sync() -> tuple[np.ndarray, int]:
            with contextlib.redirect_stdout(io.StringIO()):
                wav, sr, _ = self._model.infer(
                    ref_file=str(config.F5_TTS_REF_AUDIO_PATH),
                    ref_text=config.F5_TTS_REF_TEXT,
                    gen_text=clean,
                    nfe_step=config.F5_TTS_NFE_STEP,
                    speed=config.F5_TTS_SPEED,
                    show_info=lambda *_args, **_kwargs: None,
                    progress=None,
                )
            return np.asarray(wav, dtype=np.float32), int(sr)

        async with self._lock:
            wav, sr = await asyncio.to_thread(_infer_sync)
        if wav.ndim > 1:
            wav = wav.mean(axis=-1)
        if sr != config.AUDIO_SAMPLE_RATE and len(wav) > 0:
            ratio = config.AUDIO_SAMPLE_RATE / float(sr)
            new_len = max(1, int(round(len(wav) * ratio)))
            wav = np.interp(
                np.linspace(0.0, len(wav) - 1, new_len),
                np.arange(len(wav)),
                wav,
            ).astype(np.float32)
        pcm = np.clip(wav * 32767.0, -32768.0, 32767.0).astype(np.int16)
        return pcm.tobytes()

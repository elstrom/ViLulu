"""Engine TTS ArboTTS (VITS Indonesia, CPU) — pengganti cepat untuk F5-TTS."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import AsyncIterator

import numpy as np

from core.audio.tts_base import TTSEngineBase
from core.scripts import config


def _resample(mono: np.ndarray, src_rate: int, dst_rate: int) -> np.ndarray:
    if src_rate == dst_rate or len(mono) == 0:
        return mono
    try:
        from scipy.signal import resample_poly

        from math import gcd

        factor = gcd(src_rate, dst_rate)
        return resample_poly(mono, dst_rate // factor, src_rate // factor).astype(np.float32)
    except Exception:
        count = int(round(len(mono) * dst_rate / src_rate))
        src_idx = np.linspace(0, len(mono) - 1, count, dtype=np.float64)
        return np.interp(src_idx, np.arange(len(mono)), mono).astype(np.float32)


_log = logging.getLogger(__name__)


def _enable_cuda_provider() -> None:
    # arbotts memaksa CPUExecutionProvider saja; shim ini membukanya ke CUDA saat runtime.
    import onnxruntime as real_ort
    import arbotts.synthesizer as synth

    if getattr(synth.ort, '_vilulu_cuda', False):
        return
    try:
        real_ort.preload_dlls()
    except Exception as exc:
        _log.warning('preload_dlls gagal: %s', exc)
    if 'CUDAExecutionProvider' not in real_ort.get_available_providers():
        _log.warning('CUDAExecutionProvider tidak tersedia; arbotts tetap CPU')
        return

    class _OrtProxy:
        _vilulu_cuda = True

        def __getattr__(self, name):
            return getattr(real_ort, name)

        def InferenceSession(self, path, sess_options=None, providers=None, **kwargs):
            if providers is None or list(providers) == ['CPUExecutionProvider']:
                providers = ['CUDAExecutionProvider', 'CPUExecutionProvider']
            return real_ort.InferenceSession(path, sess_options=sess_options, providers=providers, **kwargs)

    synth.ort = _OrtProxy()
    _log.info('arbotts: shim CUDA aktif')


class ArboTTSEngine(TTSEngineBase):
    """Suara perempuan Indonesia (Nina, FP32) — sintesis ±0,2x durasi audio."""

    name = "arbotts_nina"
    # FP32 (nina) dipakai: di GPU lebih cepat dari INT8 (ConvInteger jatuh ke CPU, Memcpy 754 vs 56).
    tier = "nina"
    speaker = "arbo"

    def __init__(self) -> None:
        self._engine = None
        self._lock = asyncio.Lock()

    async def warm_up(self) -> None:
        if self._engine is not None:
            return
        async with self._lock:
            if self._engine is not None:
                return

            def _load():
                from arbotts.synthesizer import ArboTTS

                _enable_cuda_provider()
                return ArboTTS(tier=self.tier)

            self._engine = await asyncio.to_thread(_load)
            _sess = getattr(self._engine, 'session', None)
            _prov = _sess.get_providers() if _sess is not None else []
            _log.info('arbotts_nina provider aktif: %s', _prov)
            if 'CUDAExecutionProvider' not in _prov:
                _log.warning('arbotts_nina berjalan di CPU (provider: %s)', _prov)

    async def synthesize_pcm(self, text: str) -> bytes:
        clean = (text or "").strip()
        if not clean:
            return b""
        await self.warm_up()

        def _run() -> bytes:
            audio, _latency_ms = self._engine.synthesize(clean, lang="id", speaker=self.speaker)
            mono = np.asarray(audio, dtype=np.float32).squeeze()
            if mono.ndim > 1:
                mono = mono.mean(axis=0)
            mono = _resample(mono, 22050, config.AUDIO_SAMPLE_RATE)
            peak = float(np.abs(mono).max()) if len(mono) else 0.0
            if peak > 1.0:
                mono = mono / peak
            return np.clip(mono * 32767.0, -32768, 32767).astype(np.int16).tobytes()

        async with self._lock:
            return await asyncio.to_thread(_run)

    async def stream_pcm(self, text: str) -> AsyncIterator[bytes]:
        pcm = await self.synthesize_pcm(text)
        if pcm:
            yield pcm

    async def aclose(self) -> None:
        self._engine = None

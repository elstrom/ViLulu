"""Local GPU F5-TTS Indonesian fine-tuned voice synthesis engine."""

from __future__ import annotations

import asyncio
import contextlib
import io
import re
from typing import Any

import numpy as np

from core.scripts import config
from core.audio.text_sanitizer import sanitize_for_tts
from core.audio.tts_base import TTSEngineBase
from core.telemetry.logger import get_logger

_log = get_logger("audio.f5_tts")

_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+")
_CLAUSE_SPLIT_RE = re.compile(r"(?<=[,;:])\s+")
_MIN_STANDALONE_WORDS = 3


def _split_text_segments(text: str, max_words: int) -> list[str]:
    """Split sanitized text into sentence/clause segments bounded by max_words for stable F5-TTS."""
    stripped = " ".join(text.split()).strip()
    if not stripped:
        return []
    limit = max(4, int(max_words))
    raw_sentences = [s.strip() for s in _SENTENCE_SPLIT_RE.split(stripped) if s.strip()]

    expanded: list[str] = []
    for sentence in raw_sentences:
        words = sentence.split()
        if len(words) <= limit:
            expanded.append(sentence)
            continue
        clauses = [c.strip() for c in _CLAUSE_SPLIT_RE.split(sentence) if c.strip()]
        buf: list[str] = []
        buf_words = 0
        for clause in clauses:
            c_words = clause.split()
            if len(c_words) > limit:
                if buf:
                    expanded.append(" ".join(buf))
                    buf, buf_words = [], 0
                for i in range(0, len(c_words), limit):
                    expanded.append(" ".join(c_words[i : i + limit]))
            elif buf and buf_words + len(c_words) > limit:
                expanded.append(" ".join(buf))
                buf = [clause]
                buf_words = len(c_words)
            else:
                buf.append(clause)
                buf_words += len(c_words)
        if buf:
            expanded.append(" ".join(buf))

    merged: list[str] = []
    for seg in expanded:
        seg_words = len(seg.split())
        if merged and (seg_words <= _MIN_STANDALONE_WORDS or len(merged[-1].split()) <= _MIN_STANDALONE_WORDS):
            if len(merged[-1].split()) + seg_words <= limit:
                merged[-1] = f"{merged[-1]} {seg}"
                continue
        merged.append(seg)
    return merged


def _apply_edge_fade(wav: np.ndarray, sample_rate: int, fade_ms: int) -> np.ndarray:
    """Apply short linear fade-in and fade-out to prevent hard cuts or clicks between segments."""
    if len(wav) < 4 or fade_ms <= 0:
        return wav
    fade_samples = min(int(round(sample_rate * fade_ms / 1000.0)), len(wav) // 4)
    if fade_samples <= 1:
        return wav
    out = wav.copy()
    ramp = np.linspace(0.0, 1.0, fade_samples, dtype=np.float32)
    out[:fade_samples] *= ramp
    out[-fade_samples:] *= ramp[::-1]
    return out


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

    @staticmethod
    def _to_target_mono(wav: np.ndarray, sr: int) -> np.ndarray:
        """Convert audio array to mono float32 resampled at AUDIO_SAMPLE_RATE."""
        mono = wav.mean(axis=-1) if wav.ndim > 1 else wav
        mono = np.asarray(mono, dtype=np.float32)
        if sr != config.AUDIO_SAMPLE_RATE and len(mono) > 0:
            ratio = config.AUDIO_SAMPLE_RATE / float(sr)
            new_len = max(1, int(round(len(mono) * ratio)))
            mono = np.interp(
                np.linspace(0.0, len(mono) - 1, new_len),
                np.arange(len(mono)),
                mono,
            ).astype(np.float32)
        return mono

    async def synthesize_pcm(self, text: str) -> bytes:
        """Synthesize text with F5-TTS (sentence-split with smooth fades & pauses) as 24kHz mono int16 PCM."""
        clean = sanitize_for_tts(text)
        if not clean:
            return b""
        if self._model is None:
            await self.warm_up()

        max_words = getattr(config, "F5_TTS_MAX_WORDS_PER_SEGMENT", 14)
        pause_ms = getattr(config, "F5_TTS_SEGMENT_PAUSE_MS", 100)
        fade_ms = getattr(config, "F5_TTS_SEGMENT_FADE_MS", 15)
        segments = _split_text_segments(clean, max_words=max_words)
        if not segments:
            return b""

        try:
            import soundfile as _sf

            ref_seconds = float(_sf.info(str(config.F5_TTS_REF_AUDIO_PATH)).duration)
        except Exception:
            ref_seconds = 0.0
        ref_words = max(1, len(str(config.F5_TTS_REF_TEXT).split()))
        sec_per_word = (ref_seconds / ref_words) if ref_seconds > 0 else 0.42
        sec_per_word = min(0.90, max(0.25, sec_per_word))

        pause_samples = max(0, int(round(config.AUDIO_SAMPLE_RATE * pause_ms / 1000.0)))
        silence = np.zeros(pause_samples, dtype=np.float32) if pause_samples > 0 else None

        def _infer(speed: float) -> list[tuple[np.ndarray, int]]:
            outputs: list[tuple[np.ndarray, int]] = []
            with contextlib.redirect_stdout(io.StringIO()):
                for seg in segments:
                    wav, sr, _ = self._model.infer(
                        ref_file=str(config.F5_TTS_REF_AUDIO_PATH),
                        ref_text=config.F5_TTS_REF_TEXT,
                        gen_text=seg,
                        nfe_step=config.F5_TTS_NFE_STEP,
                        speed=speed,
                        show_info=lambda *_args, **_kwargs: None,
                        progress=None,
                    )
                    outputs.append((np.asarray(wav, dtype=np.float32), int(sr)))
            return outputs

        def _stitch(raw_segments: list[tuple[np.ndarray, int]]) -> np.ndarray:
            stitched: list[np.ndarray] = []
            for raw_wav, sr in raw_segments:
                mono = self._to_target_mono(raw_wav, sr)
                if len(mono) == 0:
                    continue
                mono = _apply_edge_fade(mono, config.AUDIO_SAMPLE_RATE, fade_ms)
                if stitched and silence is not None:
                    stitched.append(silence)
                stitched.append(mono)
            if not stitched:
                return np.zeros(0, dtype=np.float32)
            return stitched[0] if len(stitched) == 1 else np.concatenate(stitched)

        def _tail_cut(wave_data: np.ndarray) -> bool:
            """True kalau 120 ms terakhir masih bersuara: tanda kalimat terpotong."""
            window = int(0.12 * config.AUDIO_SAMPLE_RATE)
            if len(wave_data) < window * 2:
                return False
            tail = wave_data[-window:]
            return float(np.sqrt((tail * tail).mean())) > 0.02

        full_wav = np.zeros(0, dtype=np.float32)
        async with self._lock:
            speed = float(config.F5_TTS_SPEED)
            for attempt in range(3):
                raw_segments = await asyncio.to_thread(_infer, speed)
                full_wav = _stitch(raw_segments)
                if len(full_wav) == 0 or not _tail_cut(full_wav):
                    if attempt:
                        _log.info("F5-TTS: kalimat utuh setelah speed %.2f (%.2fs)", speed, len(full_wav) / config.AUDIO_SAMPLE_RATE)
                    break
                speed = round(speed * 0.85, 3)
                _log.warning("F5-TTS: ujung audio terpotong pada %.2fs, ulang dengan speed %.2f",
                             len(full_wav) / config.AUDIO_SAMPLE_RATE, speed)
            else:
                _log.warning("F5-TTS: setelah 3 percobaan ujung audio masih terpotong")

        if len(full_wav) == 0:
            return b""
        pcm = np.clip(full_wav * 32767.0, -32768.0, 32767.0).astype(np.int16)
        return pcm.tobytes()

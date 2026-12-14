"""Audio analysis for avatar lip sync.

Turns a TTS PCM chunk into a short timeline of per-frame mouth targets:
openness (jaw), vowel form (smile / pucker) and pitch. This is the
"spectrogram" stage between TTS output and Live2D parameters.

Everything is plain numpy so it runs in a few milliseconds per clause.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

FRAME_MS = 40
F0_MIN = 80.0
F0_MAX = 400.0

# Frames quieter than this are treated as silence (closed mouth).
_SILENCE_FLOOR_DB = -45.0
# Minimum dynamic range (dB) between noise floor and speech peak. Below this
# the chunk is considered silent/unusable and the mouth stays shut.
_MIN_RANGE_DB = 6.0
# How far above the estimated noise floor the first fully-open frame sits.
_GATE_OFFSET_DB = 5.0


@dataclass(slots=True)
class LipFrame:
    """One 40 ms slice of speech mapped to avatar controls."""

    t: float        # seconds from the start of the chunk
    open: float     # 0..1 jaw openness
    form: float     # -1..1 mouth form (negative = rounded, positive = wide)
    energy: float   # 0..1 loudness (drives body bounce)
    f0: float       # Hz, 0.0 when unvoiced


def _decode(pcm_bytes: bytes) -> np.ndarray:
    if not pcm_bytes:
        return np.zeros(0, dtype=np.float32)
    usable = len(pcm_bytes) - (len(pcm_bytes) % 2)
    if usable <= 0:
        return np.zeros(0, dtype=np.float32)
    return np.frombuffer(pcm_bytes[:usable], dtype=np.int16).astype(np.float32) / 32768.0


def _estimate_f0(frame: np.ndarray, sample_rate: int) -> float:
    """Autocorrelation pitch estimate; 0.0 when the frame is unvoiced."""
    x = frame - frame.mean()
    if x.size < 64 or float(np.max(np.abs(x))) < 1e-3:
        return 0.0
    lag_min = max(2, int(sample_rate / F0_MAX))
    lag_max = min(int(sample_rate / F0_MIN), x.size - 1)
    if lag_max <= lag_min:
        return 0.0
    ac = np.correlate(x, x, mode="full")[x.size - 1:]
    if ac[0] <= 0.0:
        return 0.0
    lag = int(np.argmax(ac[lag_min:lag_max])) + lag_min
    if ac[lag] < 0.3 * ac[0]:
        return 0.0
    return float(sample_rate / lag)


def _band_form(frames: np.ndarray, sample_rate: int) -> np.ndarray:
    """Vowel-form proxy: relative energy of the F2 band (900-2600 Hz) vs F1 band.

    Rounded vowels (/o/, /u/) keep their energy low, wide vowels (/i/, /e/)
    push energy into the second formant, which maps well onto ParamMouthForm.
    Pre-emphasis removes glottal spectral tilt so neutral vowels stay near 0.
    """
    emph = np.empty_like(frames)
    emph[:, 0] = frames[:, 0]
    emph[:, 1:] = frames[:, 1:] - 0.95 * frames[:, :-1]
    window = np.hanning(emph.shape[1]).astype(np.float32)
    spectrum = np.abs(np.fft.rfft(emph * window, axis=1))
    freqs = np.fft.rfftfreq(frames.shape[1], d=1.0 / sample_rate)
    low_band = (freqs >= 200.0) & (freqs < 900.0)
    mid_band = (freqs >= 900.0) & (freqs < 2600.0)
    low = spectrum[:, low_band].sum(axis=1)
    mid = spectrum[:, mid_band].sum(axis=1)
    return (mid - low) / (mid + low + 1e-9)


def analyze_pcm_frames(
    pcm_bytes: bytes,
    sample_rate: int = 24000,
    frame_ms: int = FRAME_MS,
) -> list[LipFrame]:
    """Split mono int16 PCM into frames with normalized mouth targets."""
    samples = _decode(pcm_bytes)
    if samples.size == 0:
        return []

    frame_len = max(32, int(round(sample_rate * frame_ms / 1000.0)))
    n_frames = max(1, int(np.ceil(samples.size / frame_len)))
    padded = np.zeros(n_frames * frame_len, dtype=np.float32)
    padded[: samples.size] = samples
    frames = padded.reshape(n_frames, frame_len)

    rms = np.sqrt(np.mean(frames * frames, axis=1))
    db = 20.0 * np.log10(rms + 1e-6)

    floor_db = float(np.percentile(db, 10))
    peak_db = float(np.percentile(db, 95))
    # Reject quiet audio, or low-level steady hum without speech peaks.
    if peak_db < _SILENCE_FLOOR_DB or (peak_db < -32.0 and (peak_db - floor_db) < _MIN_RANGE_DB):
        return [LipFrame(i * frame_ms / 1000.0, 0.0, 0.0, 0.0, 0.0) for i in range(n_frames)]

    effective_floor = floor_db if (peak_db - floor_db) >= _MIN_RANGE_DB else _SILENCE_FLOOR_DB
    gate_db = max(effective_floor + _GATE_OFFSET_DB, _SILENCE_FLOOR_DB)
    span_db = max(_MIN_RANGE_DB, peak_db - gate_db)
    open_raw = np.clip((db - gate_db) / span_db, 0.0, 1.0) ** 0.75

    forms_raw = _band_form(frames, sample_rate)
    form_raw = np.clip(forms_raw * 1.3, -1.0, 1.0)
    form_raw[open_raw < 0.05] = 0.0

    # Asymmetric smoothing: snappy attack, gentler release reads as natural speech.
    openness = np.empty_like(open_raw)
    forms = np.empty_like(form_raw)
    o_prev = 0.0
    f_prev = 0.0
    for i in range(n_frames):
        target = float(open_raw[i])
        coeff = 0.65 if target > o_prev else 0.35
        o_prev = o_prev + coeff * (target - o_prev)
        openness[i] = o_prev
        f_prev = f_prev + 0.4 * (float(form_raw[i]) - f_prev)
        forms[i] = f_prev

    out: list[LipFrame] = []
    for i in range(n_frames):
        f0 = _estimate_f0(frames[i], sample_rate) if openness[i] > 0.15 else 0.0
        out.append(
            LipFrame(
                t=i * frame_ms / 1000.0,
                open=round(float(openness[i]), 4),
                form=round(float(forms[i]), 4),
                energy=round(float(open_raw[i]), 4),
                f0=round(f0, 2),
            )
        )
    return out


def summarize_frames(frames: list[LipFrame]) -> dict[str, float]:
    """Small debug helper: quick stats for one chunk."""
    if not frames:
        return {"frames": 0, "open_max": 0.0, "open_mean": 0.0, "form_min": 0.0, "form_max": 0.0}
    opens = [f.open for f in frames]
    forms = [f.form for f in frames]
    return {
        "frames": len(frames),
        "open_max": round(max(opens), 3),
        "open_mean": round(sum(opens) / len(opens), 3),
        "form_min": round(min(forms), 3),
        "form_max": round(max(forms), 3),
    }

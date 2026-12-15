'''Audio analysis for avatar lip sync.

Turns TTS PCM into per-frame mouth targets: open (0..1) and form (-1 rounded, +1 wide).
Vowels use the fixed pair from the mouth table. Bilabials m, b, p close the lips.
f and v open a little. Other sounds blend. Silence closes the mouth on the same frame.
Vowel timing follows energy peaks (syllable nuclei) when the count matches the tags.
'''
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

FRAME_MS = 40
F0_MIN = 80.0
F0_MAX = 400.0

_SILENCE_FLOOR_DB = -45.0
_MIN_RANGE_DB = 6.0
_GATE_OFFSET_DB = 5.0

# symbol: (form, open). Values follow the mouth table in the daily report.
PHONE_SHAPES = {
    'a': (1.0, 1.0),
    'e': (0.5, 1.0),
    'i': (1.0, 0.3),
    'o': (0.0, 1.0),
    'u': (-1.0, 1.0),
    'm': (0.0, 0.0),
    'b': (0.0, 0.0),
    'p': (0.0, 0.0),
    'f': (0.5, 0.15),
    'v': (0.5, 0.15),
}


@dataclass(slots=True)
class LipFrame:
    '''One 40 ms slice of speech mapped to avatar controls.'''

    t: float
    open: float
    form: float
    energy: float
    f0: float


def _decode(pcm_bytes: bytes) -> np.ndarray:
    if not pcm_bytes:
        return np.zeros(0, dtype=np.float32)
    usable = len(pcm_bytes) - (len(pcm_bytes) % 2)
    if usable <= 0:
        return np.zeros(0, dtype=np.float32)
    return np.frombuffer(pcm_bytes[:usable], dtype=np.int16).astype(np.float32) / 32768.0


def _estimate_f0(frame: np.ndarray, sample_rate: int) -> float:
    x = frame - frame.mean()
    if x.size < 64 or float(np.max(np.abs(x))) < 1e-3:
        return 0.0
    lag_min = max(2, int(sample_rate / F0_MAX))
    lag_max = min(int(sample_rate / F0_MIN), x.size - 1)
    if lag_max <= lag_min:
        return 0.0
    ac = np.correlate(x, x, mode='full')[x.size - 1:]
    if ac[0] <= 0.0:
        return 0.0
    lag = int(np.argmax(ac[lag_min:lag_max])) + lag_min
    if ac[lag] < 0.3 * ac[0]:
        return 0.0
    return float(sample_rate / lag)


def _band_form(frames: np.ndarray, sample_rate: int) -> np.ndarray:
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
    phones: list | None = None,
) -> list[LipFrame]:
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
    if peak_db < _SILENCE_FLOOR_DB or (peak_db < -32.0 and (peak_db - floor_db) < _MIN_RANGE_DB):
        return [LipFrame(i * frame_ms / 1000.0, 0.0, 0.0, 0.0, 0.0) for i in range(n_frames)]

    effective_floor = floor_db if (peak_db - floor_db) >= _MIN_RANGE_DB else _SILENCE_FLOOR_DB
    gate_db = max(effective_floor + _GATE_OFFSET_DB, _SILENCE_FLOOR_DB)
    span_db = max(_MIN_RANGE_DB, peak_db - gate_db)
    open_raw = np.clip((db - gate_db) / span_db, 0.0, 1.0) ** 0.75

    forms_raw = _band_form(frames, sample_rate)
    form_raw = np.clip(forms_raw * 1.3, -1.0, 1.0)
    form_raw[open_raw < 0.05] = 0.0

    open_abs = np.full(n_frames, -1.0, dtype=np.float32)
    if phones is None:
        form_out = form_raw.astype(np.float32)
    else:
        labelled = {}
        for start, end, sym in phones:
            shape = PHONE_SHAPES.get(str(sym).lower())
            if shape is None:
                continue
            i0 = max(0, int(start * 1000.0 / frame_ms))
            i1 = min(n_frames, max(i0 + 1, int(round(end * 1000.0 / frame_ms))))
            for i in range(i0, i1):
                labelled[i] = shape
        form_out = np.zeros(n_frames, dtype=np.float32)
        cur = 0.0
        for i in range(n_frames):
            if i in labelled:
                cur, open_abs[i] = labelled[i]
            form_out[i] = cur

    openness = np.where(open_abs >= 0.0, open_abs * (open_raw > 0.0), open_raw * (open_raw >= 0.05))
    openness = np.clip(openness, 0.0, 1.0)

    out: list[LipFrame] = []
    for i in range(n_frames):
        o = float(openness[i])
        f0 = _estimate_f0(frames[i], sample_rate) if o > 0.15 else 0.0
        out.append(
            LipFrame(
                t=i * frame_ms / 1000.0,
                open=round(o, 4),
                form=round(float(form_out[i]), 4),
                energy=round(float(open_raw[i]), 4),
                f0=round(f0, 2),
            )
        )
    return out


def _fit_peaks(peaks, n, seg):
    p = list(peaks)
    if n <= 0:
        return []
    if len(p) > n:
        ranked = sorted(range(len(p)), key=lambda k: float(seg[p[k]]), reverse=True)[:n]
        p = [p[k] for k in sorted(ranked)]
    while len(p) < n:
        edges = [0] + p + [len(seg) - 1]
        gap, k = max((edges[k + 1] - edges[k], k) for k in range(len(edges) - 1))
        if gap < 2:
            break
        p.insert(k, (edges[k] + edges[k + 1]) // 2)
    return p


def clause_phones_abs(pcm_bytes, syms, sample_rate=24000, text=None):
    if not syms:
        return None
    dur = len(pcm_bytes) / 2.0 / sample_rate
    n = len(syms)
    even = [(i * dur / n, (i + 1) * dur / n, s) for i, s in enumerate(syms)]
    if not text:
        return even
    while '[V:' in text:
        i0 = text.index('[V:')
        text = text[:i0] + text[i0 + 5:]
    low = text.lower()
    pos = []
    idx = 0
    for s_ in syms:
        j = -1
        if s_ in 'aeiou':
            for q in range(idx, len(low)):
                if low[q] in 'aeiou':
                    j = q
                    break
        else:
            j = low.find(s_, idx)
        if j >= 0:
            pos.append((j, s_))
            idx = j + 1
    if len(pos) < n:
        return even

    x = np.frombuffer(pcm_bytes, dtype=np.int16).astype(np.float32) / 32768.0
    fl = max(1, int(sample_rate * 0.02))
    nn = len(x) // fl
    if nn < 3:
        return even
    rr = np.sqrt(np.mean(x[:nn * fl].reshape(nn, fl) ** 2, axis=1))
    act = np.where(rr > 0.01)[0]
    if act.size == 0:
        return even
    a0 = int(act[0])
    a1 = int(act[-1]) + 1
    seg = rr[a0:a1]
    mx = float(seg.max())

    peaks = []
    for q in range(1, len(seg) - 1):
        if seg[q] >= seg[q - 1] and seg[q] > seg[q + 1] and seg[q] >= 0.3 * mx:
            if not peaks or q - peaks[-1] >= 3:
                peaks.append(q)
            elif seg[q] > seg[peaks[-1]]:
                peaks[-1] = q

    vow = [(j, s_) for j, s_ in pos if s_ in 'aeiou']
    cons = [(j, s_) for j, s_ in pos if s_ not in 'aeiou']
    L = max(1, len(low))
    out = []
    peaks = _fit_peaks(peaks, len(vow), seg)
    if vow and len(peaks) == len(vow):
        centers = [(a0 + p) * 0.02 for p in peaks]
        bounds = [a0 * 0.02] + [(centers[k] + centers[k + 1]) / 2.0 for k in range(len(centers) - 1)] + [a1 * 0.02]
        for k, (j, s_) in enumerate(vow):
            out.append((bounds[k], max(bounds[k + 1], bounds[k] + 0.04), s_))
    else:
        base = a0 * 0.02
        span = max(0.04, (a1 - a0) * 0.02)
        for k, (j, s_) in enumerate(vow):
            nxt = vow[k + 1][0] if k + 1 < len(vow) else len(low)
            t0 = base + span * j / L
            t1 = base + span * nxt / L
            out.append((t0, max(t1, t0 + 0.04), s_))
    base = a0 * 0.02
    span = max(0.04, (a1 - a0) * 0.02)
    for j, s_ in cons:
        t0 = base + span * j / L
        out.append((t0, t0 + 0.06, s_))
    out.sort(key=lambda r: r[0])
    return out


def summarize_frames(frames: list[LipFrame]) -> dict[str, float]:
    if not frames:
        return {'frames': 0, 'open_max': 0.0, 'open_mean': 0.0, 'form_min': 0.0, 'form_max': 0.0}
    opens = [f.open for f in frames]
    forms = [f.form for f in frames]
    return {
        'frames': len(frames),
        'open_max': round(max(opens), 3),
        'open_mean': round(sum(opens) / len(opens), 3),
        'form_min': round(min(forms), 3),
        'form_max': round(max(forms), 3),
    }


def tag_otomatis(teks: str) -> str:
    out = []
    for c in teks:
        if c.lower() in 'aeioumbpfv':
            out.append('[V:' + c.lower() + ']')
        out.append(c)
    return ''.join(out)


def vokal_otomatis(teks: str, pcm_bytes: bytes, sample_rate: int = 24000) -> list[LipFrame]:
    '''Teks dan audio PCM menjadi frame mulut. Tag dibuat dari huruf teks, waktu dari audio.'''
    tagged = tag_otomatis(teks)
    syms = []
    i = 0
    while True:
        k = tagged.find('[V:', i)
        if k < 0:
            break
        syms.append(tagged[k + 3])
        i = k + 4
    phones = clause_phones_abs(pcm_bytes, syms, sample_rate, text=teks) if syms else None
    return analyze_pcm_frames(pcm_bytes, sample_rate, phones=phones)

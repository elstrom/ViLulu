
import asyncio
import json
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import numpy as np
import soundfile as sf

HERE = Path("D:/MyProjects/ViLulu/assets/rekaman_lulu/studio/tts_service.py").resolve().parent
BASE = HERE.parent

# Deteksi otomatis repo utama ViLulu
for candidate in (Path("D:/MyProjects/ViLulu"), Path("C:/AI/ViLulu"), BASE.parent.parent):
    if (candidate / "core" / "avatar" / "lipsync.py").exists():
        if str(candidate) not in sys.path:
            sys.path.insert(0, str(candidate))
        break

from core.avatar.lipsync import analyze_pcm_frames, clause_phones_abs

RUNNER_DIR = BASE / "runner"
WORK_DIR = BASE / "output" / "work"
TTS_CFG_PATH = RUNNER_DIR / "tts_config.json"
SR = 24000
TTS_SR = 22050
VOKAL_BIBIR = "aeioumbpfv"

_nina_engine: Any = None


def get_tts_config() -> dict[str, Any]:
    if TTS_CFG_PATH.exists():
        return json.loads(TTS_CFG_PATH.read_text(encoding="utf-8"))
    return {"engine": "arbotts_nina", "tier": "nina", "speaker": "arbo", "lang": "id", "latensi_audio_ms": 400}


def load_nina() -> Any:
    global _nina_engine
    if _nina_engine is None:
        from arbotts.synthesizer import ArboTTS
        cfg = get_tts_config()
        _nina_engine = ArboTTS(tier=cfg.get("tier", "nina"))
    return _nina_engine


def _resample(mono: np.ndarray, src: int, dst: int) -> np.ndarray:
    if src == dst or len(mono) == 0:
        return mono
    try:
        from math import gcd
        from scipy.signal import resample_poly
        f = gcd(src, dst)
        return resample_poly(mono, dst // f, src // f).astype(np.float32)
    except Exception:
        n = int(round(len(mono) * dst / src))
        idx = np.linspace(0, len(mono) - 1, n)
        return np.interp(idx, np.arange(len(mono)), mono).astype(np.float32)


def tag_otomatis(teks: str) -> str:
    if "[V:" in teks:
        return teks
    out = []
    for c in teks:
        if c.lower() in VOKAL_BIBIR:
            out.append(f"[V:{c.lower()}]")
        out.append(c)
    return "".join(out)


def bersih(teks: str) -> str:
    while "[V:" in teks:
        i0 = teks.index("[V:")
        i1 = teks.index("]", i0)
        teks = teks[:i0] + teks[i1 + 1:]
    return teks


def syms(teks: str) -> list[str]:
    res: list[str] = []
    i = 0
    while True:
        k = teks.find("[V:", i)
        if k < 0:
            return res
        res.append(teks[k + 3])
        i = k + 4


def analyze_wav_lipsync(wav_path: Path, teks: str = "") -> list[dict[str, float]]:
    if not wav_path.exists():
        return []
    data, sr = sf.read(str(wav_path), dtype="int16", always_2d=True)
    mono = data.mean(axis=1).astype(np.int16)
    pcm_bytes = mono.tobytes()
    phones = None
    if teks.strip():
        tagged = tag_otomatis(teks)
        bersih = bersih(tagged)
        syms = syms(tagged)
        try:
            phones = clause_phones_abs(pcm_bytes, syms, sr, text=bersih)
        except Exception:
            phones = None
    frames = analyze_pcm_frames(pcm_bytes, sample_rate=sr, frame_ms=40, phones=phones)
    return [
        {
            "t": round(float(f.t), 3),
            "open": round(float(f.open), 4),
            "form": round(float(f.form), 4),
        }
        for f in frames
    ]


def synthesize_keyframe_tts(project_name: str, keyframe_id: str, teks: str) -> dict[str, Any]:
    clean_text = (teks or "").strip()
    if not clean_text:
        raise ValueError("Teks keyframe kosong")
    safe_proj = "".join(c if c.isalnum() or c in ("", "-") else "" for c in (project_name or "untitled")).strip("") or "untitled"
    safe_kf = "".join(c if c.isalnum() or c in ("", "-") else "" for c in (keyframe_id or "kf_000")).strip("") or "kf_000"
    proj_work = WORK_DIR / safe_proj
    proj_work.mkdir(parents=True, exist_ok=True)
    wav_path = proj_work / f"{safe_kf}.wav"

    tagged = _tag_otomatis(clean_text)
    bersih = bersih(tagged)
    cfg = get_tts_config()
    engine = load_nina()
    audio, latency = engine.synthesize(bersih, lang=cfg.get("lang", "id"), speaker=cfg.get("speaker", "arbo"))
    mono = np.asarray(audio, dtype=np.float32).squeeze()
    if mono.ndim > 1:
        mono = mono.mean(axis=0)
    mono = resample(mono, TTS_SR, SR)
    peak = float(np.abs(mono).max()) if len(mono) else 0.0
    if peak > 1.0:
        mono = mono / peak
    sf.write(str(wav_path), mono, SR, subtype="PCM_16")
    durasi = round(len(mono) / SR, 3)
    lip_frames = analyze_wav_lipsync(wav_path, clean_text)
    rel_path = wav_path.relative_to(BASE).as_posix()
    return {
        "audio_file": rel_path,
        "audio_durasi": durasi,
        "lip_frames": lip_frames,
        "audio_url": f"/api/audio/{safe_proj}/{safe_kf}.wav",
    }


def play_wav_process(wav_path: Path) -> subprocess.Popen:
    cmd = f"(New-Object Media.SoundPlayer '{str(wav_path)}').PlaySync()"
    return subprocess.Popen(["powershell", "-NoProfile", "-Command", cmd])
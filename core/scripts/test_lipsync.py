"""Tes suara -> gerakan penuh (mulut, badan, mata, napas) di VTube Studio.

Contoh:
    python core/scripts/test_lipsync.py --list-devices
    python core/scripts/test_lipsync.py --beep 2 --device 4
    python core/scripts/test_lipsync.py --device 4          # loop sampai Ctrl+C
    python core/scripts/test_lipsync.py --once --no-audio
"""

from __future__ import annotations

import argparse
import asyncio
import math
import sys
import time
from pathlib import Path

import numpy as np
import sounddevice as sd

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT))

from core.avatar.lipsync import analyze_pcm_frames
from core.avatar.motion_director import MotionDirector
from core.avatar.vts_client import VTSClient
from core.audio.f5_tts_engine import F5TTSEngine
from core.engine.state_manager import StateManager
from core.scripts import config

DEFAULT_TEXT = "Halo semuanya, aku Lulu. Ini tes gerakan mulut mengikuti suara."


def decode(pcm: bytes) -> np.ndarray:
    return np.frombuffer(pcm, dtype=np.int16).astype(np.float32) / 32768.0


def list_devices() -> None:
    print("default out:", sd.default.device, flush=True)
    for index, dev in enumerate(sd.query_devices()):
        if dev["max_output_channels"] > 0:
            print(f"  [{index}] {dev['name'][:50]}  ({dev['max_output_channels']} ch)", flush=True)


def beep(seconds: float, device: int | None) -> None:
    rate = config.AUDIO_SAMPLE_RATE
    t = np.linspace(0, seconds, int(rate * seconds), endpoint=False)
    tone = (0.35 * np.sin(2 * math.pi * 440 * t)).astype(np.float32)
    print(f"memutar beep {seconds} detik ke device {device if device is not None else 'default'}…", flush=True)
    sd.play(tone, rate, device=device)
    sd.wait()
    print("beep selesai.", flush=True)


async def wait_authenticated(vts: VTSClient, seconds: float = 20.0) -> bool:
    deadline = time.time() + seconds
    while time.time() < deadline:
        if getattr(vts, "_authenticated", False):
            return True
        await asyncio.sleep(0.1)
    return False


async def report_parameters(vts: VTSClient) -> None:
    try:
        res = await vts._request("InputParameterListRequest")
    except Exception as err:
        print(f"tidak bisa membaca daftar parameter VTS: {err}", flush=True)
        return
    data = res.get("data", {}) or {}
    defaults = data.get("defaultParameters") or []
    custom = data.get("customParameters") or []
    print(f"parameter model: {len(defaults)} bawaan + {len(custom)} kustom", flush=True)
    if custom:
        print("  kustom:", ", ".join(str(p.get("name")) for p in custom), flush=True)


async def play_audio(pcm: bytes, device: int | None) -> None:
    def run() -> None:
        sd.play(decode(pcm), config.AUDIO_SAMPLE_RATE, device=device)
        sd.wait()

    await asyncio.to_thread(run)


def frame_values(open_amount: float, form: float, energy: float, t: float) -> dict[str, float]:
    """Satu set parameter lengkap: mulut dari audio, badan/mata/napas dari waktu."""
    return {
        "ParamMouthOpenY": open_amount,
        "ParamMouthForm": form,
        "ParamAngleZ": 2.5 * math.sin(t * 1.7),
        "ParamBodyAngleX": 4.0 * math.sin(t * 0.9),
        "ParamBodyAngleY": -2.0 + 3.0 * energy,
        "ParamBodyAngleZ": 2.0 * math.sin(t * 1.3),
        "ParamBreath": 0.5 + 0.5 * math.sin(t * 1.1),
        "ParamCheek": 0.35 + 0.25 * energy,
        "ParamEyeLSmile": 0.7,
        "ParamEyeRSmile": 0.7,
    }


def split_sentences(text: str) -> list[str]:
    parts, buf = [], ""
    for ch in text:
        buf += ch
        if ch in ".!?":
            if buf.strip():
                parts.append(buf.strip())
            buf = ""
    if buf.strip():
        parts.append(buf.strip())
    return parts or [text]


async def speak_once(motion: MotionDirector, engine: F5TTSEngine, text: str,
                     with_audio: bool, device: int | None, label: str) -> None:
    for index, sentence in enumerate(split_sentences(text), 1):
        motion.feed_text(sentence)
        pcm = await engine.synthesize_pcm(sentence)
        frames = analyze_pcm_frames(pcm, config.AUDIO_SAMPLE_RATE)
        motion.feed_frames(frames)
        print(f"[{label}.{index}] \"{sentence}\" -> {len(frames)} frame, {len(pcm) / 2 / config.AUDIO_SAMPLE_RATE:.2f}s", flush=True)
        if with_audio:
            await play_audio(pcm, device)
        else:
            await asyncio.sleep(len(pcm) / 2 / config.AUDIO_SAMPLE_RATE)
    motion.feed_text("")


async def main() -> int:
    parser = argparse.ArgumentParser(description="Tes lip-sync + gerak badan TTS -> VTube Studio")
    parser.add_argument("--text", default=DEFAULT_TEXT)
    parser.add_argument("--once", action="store_true")
    parser.add_argument("--no-audio", action="store_true")
    parser.add_argument("--device", type=int, default=None)
    parser.add_argument("--list-devices", action="store_true")
    parser.add_argument("--beep", type=float, default=0.0)
    args = parser.parse_args()

    if args.list_devices:
        list_devices()
        return 0
    if args.beep > 0:
        beep(args.beep, args.device)
        return 0

    state = StateManager()
    vts = VTSClient(state)
    vts.start()
    if not await wait_authenticated(vts):
        print("GAGAL: VTube Studio tidak terautentikasi.", flush=True)
        await vts.stop()
        return 1
    print("VTube Studio terautentikasi.", flush=True)
    await report_parameters(vts)

    print("Memuat F5-TTS (pertama kali 1-2 menit)…", flush=True)
    engine = F5TTSEngine()
    await engine.warm_up()

    motion = MotionDirector(vts)
    motion.start()
    try:
        loop = 0
        while True:
            loop += 1
            await speak_once(motion, engine, args.text, not args.no_audio, args.device, f"putaran {loop}")
            if args.once:
                break
            await asyncio.sleep(0.6)
    except KeyboardInterrupt:
        print("Dihentikan.", flush=True)
    finally:
        await motion.stop()
        await vts.send_parameters({"ParamMouthOpenY": 0.0})
        await vts.stop()
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))

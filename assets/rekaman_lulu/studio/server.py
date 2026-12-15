import subprocess
import os

import asyncio
import json
import time
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi import Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from .interpolator import (
    DEFAULT_PARAMS,
    PARAM_DEFS,
    build_segments_from_keyframes,
    evaluate_timeline,
    normalize_keyframes,
)
from .tts_service import (
    BASE,
    WORK_DIR,
    analyze_wav_lipsync,
    get_tts_config,
    play_wav_process,
    synthesize_keyframe_tts,
)
from .vts_bridge import VTSBridge

HERE = Path(__file__).resolve().parent
STATIC_DIR = HERE / "static"
INPUT_DIR = BASE / "input"
INPUT_DIR.mkdir(parents=True, exist_ok=True)

import logging
from logging.handlers import RotatingFileHandler

LOG_DIR = BASE / "output" / "logs"
LOG_DIR.mkdir(parents=True, exist_ok=True)
STUDIO_LOG_FILE = LOG_DIR / "studio.log"

logger = logging.getLogger("lulu.studio")
if not logger.handlers:
    logger.setLevel(logging.DEBUG)
    fmt = logging.Formatter("%(asctime)s [%(levelname)s] [%(name)s] %(message)s")
    fh = RotatingFileHandler(str(STUDIO_LOG_FILE), maxBytes=2_000_000, backupCount=3, encoding="utf-8")
    fh.setFormatter(fmt)
    sh = logging.StreamHandler()
    sh.setFormatter(fmt)
    logger.addHandler(fh)
    logger.addHandler(sh)


app = FastAPI(title="Lulu Motion & Timeline Studio", version="1.0.0")

@app.exception_handler(Exception)
async def _log_unhandled_exception(request: Request, exc: Exception) -> JSONResponse:
    logger.exception("Unhandled error on %s %s", request.method, request.url.path)
    return JSONResponse(status_code=500, content={"detail": str(exc)})
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

vts = VTSBridge()
_playback_task: asyncio.Task | None = None
_playback_state: dict[str, Any] = {"playing": False, "t": 0.0, "duration": 15.0}
_lip_cache: dict[str, list[dict[str, float]]] = {}


def _sanitize_slug(name: str) -> str:
    import re
    clean = re.sub(r"[^a-z0-9_-]+", "_", (name or "").strip().lower())
    return clean.strip("_") or "skenario_lulu"


def _default_project(name: str = "skenario_lulu") -> dict[str, Any]:
    slug = _sanitize_slug(name)
    kfs = normalize_keyframes([], 15.0)
    return {
        "nama": slug,
        "durasi_detik": 15.0,
        "fps": 30,
        "keyframes": kfs,
        "segmen": [],
    }


def _get_lip_frames(audio_rel: str, teks: str) -> list[dict[str, float]]:
    if not audio_rel:
        return []
    if audio_rel in _lip_cache:
        return _lip_cache[audio_rel]
    wav_path = BASE / audio_rel
    if not wav_path.exists():
        return []
    frames = analyze_wav_lipsync(wav_path, teks)
    _lip_cache[audio_rel] = frames
    return frames


def _sample_mouth_at(segmen: list[dict[str, Any]], t: float, latensi_sec: float = 0.0) -> tuple[bool, float, float]:
    for seg in segmen:
        mulai = float(seg.get("mulai", 0.0))
        selesai = float(seg.get("selesai", 0.0))
        if mulai <= t <= selesai:
            audio_rel = seg.get("audio_file", "")
            frames = _get_lip_frames(audio_rel, seg.get("teks", ""))
            if not frames:
                return True, 0.25, 0.2
            rel_t = max(0.0, (t - mulai) - latensi_sec)
            idx = min(len(frames) - 1, int(rel_t / 0.04))
            fr = frames[idx]
            return True, float(fr["open"]), float(fr["form"])
    return False, 0.0, 0.0


class ProjectPayload(BaseModel):
    nama: str
    durasi_detik: float = 15.0
    fps: int = 30
    keyframes: list[dict[str, Any]] = []


class TTSRequest(BaseModel):
    nama: str
    keyframe_id: str
    teks: str
    preview_audio: bool = True


class PlaybackRequest(BaseModel):
    nama: str
    durasi_detik: float = 15.0
    keyframes: list[dict[str, Any]] = []
    start_t: float = 0.0
    play_audio: bool = True


@app.on_event("startup")
async def _on_startup() -> None:
    try:
        await vts.start()
    except Exception:
        logger.exception("Gagal start VTS bridge")
        raise


@app.on_event("shutdown")
async def _on_shutdown() -> None:
    await _stop_playback()
    await vts.stop()


async def _stop_playback() -> None:
    global _playback_task
    _playback_state["playing"] = False
    if _playback_task:
        _playback_task.cancel()
        try:
            await _playback_task
        except asyncio.CancelledError:
            pass
        _playback_task = None


@app.get("/", response_class=HTMLResponse)
async def index() -> HTMLResponse:
    html_path = STATIC_DIR / "index.html"
    return HTMLResponse(html_path.read_text(encoding="utf-8"))


@app.get("/api/meta")
async def get_meta() -> dict[str, Any]:
    return {
        "param_defs": PARAM_DEFS,
        "default_params": DEFAULT_PARAMS,
        "vts": {
            "connected": vts.connected,
            "model_name": vts.model_name,
            "last_error": vts.last_error,
        },
        "input_dir": str(INPUT_DIR),
    }


@app.get("/api/vts/status")
async def get_vts_status() -> dict[str, Any]:
    return {
        "connected": vts.connected,
        "model_name": vts.model_name,
        "last_error": vts.last_error,
        "playback": _playback_state,
    }


@app.get("/api/projects")
async def list_projects() -> dict[str, Any]:
    files = sorted(INPUT_DIR.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True)
    items = []
    for f in files:
        items.append({
            "filename": f.name,
            "nama": f.stem,
            "updated_at": f.stat().st_mtime,
        })
    if not items:
        default_proj = _default_project("lulu_intro_01")
        target = INPUT_DIR / "lulu_intro_01.json"
        target.write_text(json.dumps(default_proj, indent=2, ensure_ascii=False), encoding="utf-8")
        items.append({"filename": target.name, "nama": target.stem, "updated_at": target.stat().st_mtime})
    return {"projects": items}


@app.get("/api/projects/{nama}")
async def load_project(nama: str) -> dict[str, Any]:
    slug = _sanitize_slug(nama)
    target = INPUT_DIR / f"{slug}.json"
    if not target.exists():
        raise HTTPException(status_code=404, detail=f"Project {slug}.json tidak ditemukan")
    raw = json.loads(target.read_text(encoding="utf-8-sig"))
    dur = float(raw.get("durasi_detik", 15.0))
    kfs = normalize_keyframes(raw.get("keyframes", []), dur)
    # Jika file lama hanya punya segmen tanpa keyframes, konversi segmen ke keyframes otomatis
    if not raw.get("keyframes") and raw.get("segmen"):
        converted = []
        for idx, seg in enumerate(raw["segmen"]):
            converted.append({
                "id": f"kf{idx:03d}",
                "waktu": float(seg.get("mulai", 0.0)),
                "easing": "ease_in_out",
                "params": dict(DEFAULT_PARAMS),
                "teks": seg.get("teks", ""),
                "label": seg.get("gerakan", f"Segmen {idx + 1}"),
            })
        kfs = normalize_keyframes(converted, dur)
    raw["nama"] = slug
    raw["durasi_detik"] = dur
    raw["fps"] = int(raw.get("fps", 30))
    raw["keyframes"] = kfs
    raw["segmen"] = build_segments_from_keyframes(kfs, dur)
    return raw


@app.post("/api/projects/save")
async def save_project(payload: ProjectPayload) -> dict[str, Any]:
    slug = _sanitize_slug(payload.nama)
    dur = max(1.0, float(payload.durasi_detik))
    kfs = normalize_keyframes(payload.keyframes, dur)
    segmen = build_segments_from_keyframes(kfs, dur)
    doc = {
        "nama": slug,
        "durasi_detik": round(dur, 3),
        "fps": int(payload.fps or 30),
        "keyframes": kfs,
        "segmen": segmen,
    }
    target = INPUT_DIR / f"{slug}.json"
    target.write_text(json.dumps(doc, indent=2, ensure_ascii=False), encoding="utf-8")
    return {"ok": True, "path": str(target), "project": doc}


@app.post("/api/tts/generate")
async def generate_tts(req: TTSRequest) -> dict[str, Any]:
    loop = asyncio.get_running_loop()
    try:
        result = await loop.run_in_executor(
            None, synthesize_keyframe_tts, req.nama, req.keyframe_id, req.teks
        )
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    _lip_cache[result["audio_file"]] = result["lip_frames"]
    if req.preview_audio:
        wav_path = BASE / result["audio_file"]
        asyncio.create_task(_preview_single_tts(wav_path, result["lip_frames"]))
    return {
        "ok": True,
        "audio_file": result["audio_file"],
        "audio_durasi": result["audio_durasi"],
        "audio_url": result["audio_url"],
    }


async def _preview_single_tts(wav_path: Path, lip_frames: list[dict[str, float]]) -> None:
    if not wav_path.exists():
        return
    proc = play_wav_process(wav_path)
    t0 = time.perf_counter()
    try:
        while proc.poll() is None:
            elapsed = time.perf_counter() - t0
            if lip_frames:
                idx = min(len(lip_frames) - 1, int(elapsed / 0.04))
                fr = lip_frames[idx]
                vts.set_params({
                    "MouthOpen": float(fr["open"]),
                    "MouthSmile": max(0.0, min(1.0, (float(fr["form"]) + 1.0) * 0.5)),
                })
            await asyncio.sleep(0.025)
    finally:
        vts.set_params({"MouthOpen": 0.0})


@app.get("/api/audio/{proj}/{filename}")
async def get_audio_file(proj: str, filename: str) -> FileResponse:
    target = WORK_DIR / proj / filename
    if not target.exists():
        raise HTTPException(status_code=404, detail="File audio belum dibuat")
    return FileResponse(str(target), media_type="audio/wav")


@app.post("/api/timeline/play")
async def start_playback(req: PlaybackRequest) -> dict[str, Any]:
    global _playback_task
    await _stop_playback()
    dur = max(1.0, float(req.durasi_detik))
    kfs = normalize_keyframes(req.keyframes, dur)
    segmen = build_segments_from_keyframes(kfs, dur)
    start_t = max(0.0, min(dur, float(req.start_t)))
    if start_t >= dur - 0.05:
        start_t = 0.0
    _playback_task = asyncio.create_task(_run_playback_loop(kfs, segmen, dur, start_t, req.play_audio))
    return {"ok": True, "start_t": start_t}


@app.post("/api/timeline/stop")
async def stop_playback() -> dict[str, Any]:
    await _stop_playback()
    return {"ok": True}


async def _run_playback_loop(
    kfs: list[dict[str, Any]],
    segmen: list[dict[str, Any]],
    dur: float,
    start_t: float,
    play_audio: bool,
) -> None:
    cfg = get_tts_config()
    latensi_sec = float(cfg.get("latensi_audio_ms", 0)) / 1000.0
    triggered: set[str] = set()
    procs: list[Any] = []
    _playback_state["playing"] = True
    _playback_state["duration"] = dur
    wall_start = time.perf_counter() - start_t
    try:
        while _playback_state["playing"]:
            t = time.perf_counter() - wall_start
            if t > dur:
                _playback_state["t"] = dur
                break
            _playback_state["t"] = round(t, 3)
            pose = evaluate_timeline(kfs, t)

            if play_audio:
                for seg in segmen:
                    kid = str(seg.get("keyframe_id", seg.get("mulai")))
                    mulai = float(seg.get("mulai", 0.0))
                    if kid not in triggered and t >= mulai and (t - mulai) < 0.25:
                        triggered.add(kid); print('[EXPORT sync] trigger', kid, 't=', round(t, 3), 'mulai=', round(mulai, 3))
                        aud_rel = seg.get("audio_file", "")
                        if aud_rel:
                            wav_p = BASE / aud_rel
                            if wav_p.exists():
                                procs.append(play_wav_process(wav_p))

            speaking, mouth_open, mouth_form = _sample_mouth_at(segmen, t, latensi_sec)
            if speaking:
                pose["MouthOpen"] = mouth_open
                pose["MouthSmile"] = max(0.0, min(1.0, (mouth_form + 1.0) * 0.5))

            vts.set_params(pose)
            await asyncio.sleep(1.0 / 35.0)
    except asyncio.CancelledError:
        pass
    finally:
        _playback_state["playing"] = False
        vts.set_params({"MouthOpen": 0.0})
        for p in procs:
            try:
                if p.poll() is None:
                    p.terminate()
            except Exception:
                pass


@app.websocket("/ws/live")
async def ws_live(websocket: WebSocket) -> None:
    await websocket.accept()
    try:
        while True:
            raw = await websocket.receive_text()
            msg = json.loads(raw)
            mtype = msg.get("type")
            if mtype == "set_params":
                params = msg.get("params") or {}
                vts.set_params(params)
            elif mtype == "scrub":
                t = float(msg.get("t", 0.0))
                kfs = msg.get("keyframes") or []
                pose = evaluate_timeline(kfs, t)
                vts.set_params(pose)
                await websocket.send_text(json.dumps({"type": "pose", "t": t, "params": pose}))
            elif mtype == "ping":
                await websocket.send_text(json.dumps({
                    "type": "status",
                    "connected": vts.connected,
                    "model_name": vts.model_name,
                    "last_error": vts.last_error,
                    "playback": _playback_state,
                }))
    except WebSocketDisconnect:
        pass

import re as _re
from .export_sep import build_audio_timeline, mux_video_audio

OUTPUT_DIR = BASE / "output"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
FFMPEG_BIN = (
    os.environ.get("REKAM_FFMPEG")
    or "ffmpeg"
)
KAMERA_NAME = "VTubeStudioCam"
AUDIO_CAPTURE_NAME = "CABLE Output (VB-Audio Virtual Cable)"

_export_task: asyncio.Task | None = None
_export_proc: subprocess.Popen | None = None
_export_state: dict[str, Any] = {
    "status": "idle",
    "progress": 0.0,
    "t": 0.0,
    "duration": 0.0,
    "output_file": "",
    "output_url": "",
    "message": "",
    "format": "mov",
}


class ExportRequest(BaseModel):
    nama: str
    durasi_detik: float = 15.0
    fps: int = 30
    keyframes: list[dict[str, Any]] = []
    format: str = "mov"
    skip_cable_check: bool = True


def _resolve_ffmpeg() -> str:
    if Path(FFMPEG_BIN).exists():
        return FFMPEG_BIN
    import shutil
    found = shutil.which("ffmpeg")
    if found:
        return found
    raise RuntimeError("FFmpeg tidak ditemukan. Set REKAM_FFMPEG atau install ffmpeg.")


def _check_cable_sync(ffmpeg_exe: str) -> bool:
    WORK_DIR.mkdir(parents=True, exist_ok=True)
    wav = WORK_DIR / "cek_audio_studio.wav"
    import numpy as np
    import soundfile as sf
    sr = 24000
    nada = (np.sin(2 * np.pi * 1000 * np.arange(int(sr * 0.5)) / sr) * 0.3).astype(np.float32)
    sf.write(str(wav), nada, sr, subtype="PCM_16")
    cmd = [
        ffmpeg_exe, "-hide_banner", "-f", "dshow",
        "-i", f"audio={AUDIO_CAPTURE_NAME}",
        "-t", "1.5", "-af", "volumedetect", "-f", "null", "-"
    ]
    rec = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
    time.sleep(0.35)
    plr = play_wav_process(wav)
    try:
        _, err = rec.communicate(timeout=15)
    except subprocess.TimeoutExpired:
        rec.kill()
        err = ""
    plr.wait(timeout=10)
    m = _re.search(r"mean_volume: (-?[0-9.]+) dB", err or "")
    return bool(m and float(m.group(1)) > -55)


def _start_ffmpeg_capture(ffmpeg_exe: str, out_path: Path, fps: int, fmt: str) -> subprocess.Popen:
    if fmt == "mp4":
        v_args = ["-c:v", "h264_nvenc", "-preset", "p5", "-cq", "19", "-pix_fmt", "yuv420p"]
        a_args = ["-c:a", "aac", "-b:a", "192k"]
    else:
        v_args = ["-c:v", "hevc_nvenc", "-preset", "p5", "-cq", "18", "-pix_fmt", "yuv420p"]
        a_args = ["-c:a", "pcm_s16le"]
    cmd = [
        ffmpeg_exe, "-y", "-hide_banner", "-loglevel", "error",
        "-rtbufsize", "1G", "-f", "dshow", "-use_wallclock_as_timestamps", "1",
        "-i", f"video={KAMERA_NAME}",
        "-vf", "fps=" + str(fps), *v_args, "-an", "-movflags", "+frag_keyframe+empty_moov", str(out_path)
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
    time.sleep(1.8)
    if proc.poll() is not None:
        err_txt = (proc.stderr.read() or b"").decode("utf-8", errors="ignore").strip()
        raise RuntimeError(f"FFmpeg gagal mulai ({err_txt or 'cek VTubeStudioCam & CABLE Output'}).")
    return proc


def _stop_ffmpeg_capture(proc: subprocess.Popen | None) -> None:
    if not proc:
        return
    try:
        if proc.stdin:
            proc.stdin.write(b"q")
            proc.stdin.flush()
    except Exception:
        pass
    try:
        proc.wait(timeout=900)
    except subprocess.TimeoutExpired:
        proc.kill()


async def _run_export_job(slug: str, dur: float, fps: int, kfs: list[dict[str, Any]], fmt: str, skip_cable_check: bool) -> None:
    global _export_proc
    loop = asyncio.get_running_loop()
    procs_audio: list[Any] = []
    try:
        _export_state.update({
            "status": "preparing",
            "progress": 2.0,
            "t": 0.0,
            "duration": dur,
            "output_file": "",
            "output_url": "",
            "format": fmt,
            "message": "Menyiapkan TTS & lip-sync semua keyframe...",
        })

        ffmpeg_exe = _resolve_ffmpeg()

        updated = False
        speech_kfs = [k for k in kfs if (k.get("teks") or "").strip()]
        for idx, kf in enumerate(speech_kfs):
            aud_rel = kf.get("audio_file", "")
            if not aud_rel or not (BASE / aud_rel).exists():
                _export_state["message"] = f"Generate suara TTS ({idx + 1}/{len(speech_kfs)})..."
                res = await loop.run_in_executor(
                    None, synthesize_keyframe_tts, slug, kf["id"], kf["teks"]
                )
                kf["audio_file"] = res["audio_file"]
                kf["audio_durasi"] = res["audio_durasi"]
                _lip_cache[res["audio_file"]] = res["lip_frames"]
                updated = True

        segmen = build_segments_from_keyframes(kfs, dur)
        if updated:
            doc = {"nama": slug, "durasi_detik": round(dur, 3), "fps": fps, "keyframes": kfs, "segmen": segmen}
            (INPUT_DIR / f"{slug}.json").write_text(json.dumps(doc, indent=2, ensure_ascii=False), encoding="utf-8")

        if not skip_cable_check:
            _export_state["message"] = "Mengecek routing audio CABLE Output..."
            ok_cable = await loop.run_in_executor(None, _check_cable_sync, ffmpeg_exe)
            if not ok_cable:
                raise RuntimeError("Audio tidak terdeteksi di CABLE Output. Pastikan playback Windows = CABLE Input.")

        if not vts.connected:
            raise RuntimeError("VTube Studio belum terhubung (port 8001). Buka VTube Studio & aktifkan Virtual Camera.")

        _export_state["message"] = "Membuka kamera virtual VTS & memulai perekaman FFmpeg..."
        _export_state["progress"] = 5.0
        ext = "mp4" if fmt == "mp4" else "mov"
        ts = time.strftime("%Y%m%d_%H%M%S")
        out_name = f"{slug}_{ts}.{ext}"
        out_path = OUTPUT_DIR / out_name

        vts.set_params(evaluate_timeline(kfs, 0.0))
        await asyncio.sleep(1.0)  # pose awal diterapkan VTS sebelum rekam
        ff_t0 = time.perf_counter()
        _export_proc = await loop.run_in_executor(None, _start_ffmpeg_capture, ffmpeg_exe, out_path, fps, fmt)

        vts.set_params(evaluate_timeline(kfs, 0.0))
        await asyncio.sleep(1.5)  # warm-up: tahan pose awal sampai kamera virtual mengirim frame

        _export_state["status"] = "recording"
        _export_state["message"] = f"Merekam video ({out_name})..."

        cfg = get_tts_config()
        latensi_sec = float(cfg.get("latensi_audio_ms", 0)) / 1000.0
        triggered: set[str] = set()
        wall_start = time.perf_counter()
        cap_offset = wall_start - ff_t0
        print('[EXPORT sync] cap_offset', round(cap_offset, 3))

        while _export_state["status"] == "recording":
            t = time.perf_counter() - wall_start
            if t > dur:
                _export_state["t"] = round(dur, 2)
                _export_state["progress"] = 95.0
                break
            _export_state["t"] = round(t, 2)
            _export_state["progress"] = round(5.0 + (t / dur) * 90.0, 1)
            _export_state["message"] = f"Merekam {t:.1f}s / {dur:.1f}s -> {out_name}"

            pose = evaluate_timeline(kfs, t)
            if t < 0.4: pose['FaceAngleZ'] = 30.0
            for seg in segmen:
                kid = str(seg.get("keyframe_id", seg.get("mulai")))
                mulai = float(seg.get("mulai", 0.0))
                if kid not in triggered and t >= mulai and (t - mulai) < 0.25:
                    triggered.add(kid); print('[EXPORT sync] trigger', kid, 't=', round(t, 3), 'mulai=', round(mulai, 3))
                    aud_rel = seg.get("audio_file", "")
                    if aud_rel:
                        wav_p = BASE / aud_rel
                        if wav_p.exists():
                            procs_audio.append(play_wav_process(wav_p))

            speaking, mouth_open, mouth_form = _sample_mouth_at(segmen, t, latensi_sec)
            if speaking:
                pose["MouthOpen"] = mouth_open
                pose["MouthSmile"] = max(0.0, min(1.0, (mouth_form + 1.0) * 0.5))

            vts.set_params(pose)
            if abs(t - round(t)) < 0.02: print('[EXPORT pose]', round(t, 1), 'vts=', vts.connected, 'FaceAngleX=', pose.get('FaceAngleX'), 'EyeOpenLeft=', pose.get('EyeOpenLeft'))
            await asyncio.sleep(1.0 / max(30, fps))

        _export_state["status"] = "finalizing"
        _export_state["progress"] = 97.0
        _export_state["message"] = "Menyelesaikan encoding file video..."
        vts.set_params({"MouthOpen": 0.0})

        await loop.run_in_executor(None, _stop_ffmpeg_capture, _export_proc)
        _export_proc = None

        marker_t = None
        try:
            _det = subprocess.run([ffmpeg_exe, '-hide_banner', '-i', str(out_path), '-an', '-vf', r'select=gt(scene\,0.1),showinfo', '-f', 'null', '-'], capture_output=True, text=True)
            _pts = _re.findall(r'pts_time:([0-9.]+)', _det.stderr or '')
            if _pts:
                marker_t = float(_pts[0])
        except Exception as _e:
            print('[EXPORT sync] deteksi marker gagal', _e)
        audio_base = 0.0
        print('[EXPORT sync] marker di file t=', marker_t, 'cap_offset=', round(cap_offset, 3), 'selisih=', (round(marker_t - cap_offset, 3) if marker_t is not None else None))
        print('[EXPORT sync] ff_t0=', round(ff_t0, 3), 'wall_start=', round(wall_start, 3))
        wavs = []
        for seg in segmen:
            aud_rel = seg.get('audio_file', '')
            if aud_rel and (BASE / aud_rel).exists():
                wavs.append((float(seg.get('mulai', 0.0)), BASE / aud_rel))
        print('[EXPORT sync] audio jadwal', [(round(st, 3), wp.name) for st, wp in wavs])
        mux_out = out_path.with_name(out_path.stem + '_mux' + out_path.suffix)
        audio_tl = out_path.with_name(out_path.stem + '_audio.wav')
        trim_t = cap_offset
        if wavs:
            await loop.run_in_executor(None, build_audio_timeline, wavs, dur, audio_tl)
            mux_res = await loop.run_in_executor(None, mux_video_audio, ffmpeg_exe, out_path, audio_tl, trim_t, mux_out, fmt, dur)
        else:
            mux_res = await loop.run_in_executor(None, lambda: subprocess.run([ffmpeg_exe, '-y', '-hide_banner', '-loglevel', 'error', '-ss', str(trim_t), '-i', str(out_path), '-map', '0:v', '-c:v', 'copy', '-an', str(mux_out)], capture_output=True))
        if mux_res.returncode != 0:
            print('[EXPORT mux]', mux_res.stderr.decode('utf-8', errors='ignore')[-800:])
        if mux_out.exists() and mux_out.stat().st_size > 0:
            mux_out.replace(out_path)
        if not out_path.exists() or out_path.stat().st_size == 0:
            raise RuntimeError("File output video kosong atau gagal ditulis FFmpeg.")

        size_mb = round(out_path.stat().st_size / (1024 * 1024), 2)
        _export_state.update({
            "status": "done",
            "progress": 100.0,
            "t": round(dur, 2),
            "output_file": out_name,
            "output_url": f"/api/exports/{out_name}",
            "message": f"Export selesai: {out_name} ({size_mb} MB)",
        })
    except asyncio.CancelledError:
        _export_state.update({"status": "cancelled", "message": "Export dibatalkan pengguna."
        })
        await loop.run_in_executor(None, _stop_ffmpeg_capture, _export_proc)
        _export_proc = None
    except Exception as exc:
        await loop.run_in_executor(None, _stop_ffmpeg_capture, _export_proc)
        _export_proc = None
        _export_state.update({"status": "error", "message": str(exc)})
    finally:
        vts.set_params({"MouthOpen": 0.0})
        for p in procs_audio:
            try:
                if p.poll() is None:
                    p.terminate()
            except Exception:
                pass


@app.post("/api/export/start")
async def api_export_start(req: ExportRequest) -> dict[str, Any]:
    global _export_task
    if _export_state.get("status") in ("preparing", "recording", "finalizing"):
        raise HTTPException(status_code=409, detail="Proses export video sedang berjalan.")
    await _stop_playback()
    slug = _sanitize_slug(req.nama)
    dur = max(1.0, float(req.durasi_detik))
    fps = max(15, min(60, int(req.fps or 30)))
    kfs = normalize_keyframes(req.keyframes, dur)
    fmt = "mp4" if req.format == "mp4" else "mov"
    _export_task = asyncio.create_task(_run_export_job(slug, dur, fps, kfs, fmt, req.skip_cable_check))
    return {"ok": True, "state": _export_state}


@app.post("/api/export/cancel")
async def api_export_cancel() -> dict[str, Any]:
    global _export_task
    if _export_task and not _export_task.done():
        _export_state["status"] = "cancelled"
        _export_task.cancel()
        try:
            await _export_task
        except asyncio.CancelledError:
            pass
    return {"ok": True, "state": _export_state}


@app.get("/api/export/status")
async def api_export_status() -> dict[str, Any]:
    return dict(_export_state)


@app.get("/api/exports")
async def api_list_exports() -> dict[str, Any]:
    items = []
    for ext in ("*.mov", "*.mp4"):
        for f in OUTPUT_DIR.glob(ext):
            items.append({
                "filename": f.name,
                "size_mb": round(f.stat().st_size / (1024 * 1024), 2),
                "updated_at": f.stat().st_mtime,
                "url": f"/api/exports/{f.name}",
            })
    items.sort(key=lambda x: x["updated_at"], reverse=True)
    return {"exports": items}


@app.get("/api/exports/{filename}")
async def api_download_export(filename: str) -> FileResponse:
    safe_name = Path(filename).name
    target = OUTPUT_DIR / safe_name
    if not target.exists():
        raise HTTPException(status_code=404, detail="File video tidak ditemukan")
    media = "video/mp4" if target.suffix.lower() == ".mp4" else "video/quicktime"
    return FileResponse(str(target), media_type=media, filename=safe_name)

@app.middleware("http")
async def _no_cache_and_log(request: Request, call_next):
    t0 = time.perf_counter()
    try:
        response = await call_next(request)
    except Exception as exc:
        logger.exception("Unhandled HTTP error on %s %s: %s", request.method, request.url.path, exc)
        raise
    dt_ms = (time.perf_counter() - t0) * 1000.0
    if not request.url.path.startswith("/api/export/status"):
        logger.info("%s %s -> %s (%.1fms)", request.method, request.url.path, response.status_code, dt_ms)
    if request.url.path == "/" or request.url.path.startswith("/static/"):
        response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
        response.headers["Pragma"] = "no-cache"
    return response


class ClientLogPayload(BaseModel):
    level: str = "INFO"
    source: str = "frontend"
    message: str
    url: str = ""
    stack: str = ""


@app.post("/api/logs/client")
async def api_client_log(payload: ClientLogPayload) -> dict[str, Any]:
    lvl = getattr(logging, payload.level.upper(), logging.INFO)
    logger.log(lvl, "[CLIENT:%s] %s | url=%s %s", payload.source, payload.message, payload.url, payload.stack)
    return {"ok": True}


@app.get("/api/logs")
async def api_get_logs(lines: int = 120) -> dict[str, Any]:
    if not STUDIO_LOG_FILE.exists():
        return {"log_file": str(STUDIO_LOG_FILE), "lines": []}
    all_lines = STUDIO_LOG_FILE.read_text(encoding="utf-8", errors="replace").splitlines()
    return {"log_file": str(STUDIO_LOG_FILE), "lines": all_lines[-max(10, min(1000, lines)):]}


@app.post("/api/system/restart")
async def api_system_restart() -> dict[str, Any]:
    logger.warning("Manual /api/system/restart requested by client")
    await _stop_playback()
    try:
        await vts.stop()
    except Exception as e:
        logger.warning("VTS stop during restart: %s", e)

    async def _do_restart() -> None:
        await asyncio.sleep(0.35)
        import sys
        logger.info("Spawning fresh single uvicorn worker on 127.0.0.1:8765 and exiting current process PID=%s", os.getpid())
        try:
            subprocess.Popen(
                [sys.executable, "-m", "uvicorn", "studio.server:app", "--host", "127.0.0.1", "--port", "8765"],
                cwd=str(BASE),
                stdout=open(str(LOG_DIR / "uvicorn_restart.log"), "a", encoding="utf-8"),
                stderr=subprocess.STDOUT,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0),
            )
        except Exception:
            logger.exception("Gagal menjalankan ulang server (restart)")
            try:
                await vts.start()
                logger.info("VTS disambungkan ulang setelah restart gagal")
            except Exception:
                logger.exception("Gagal menyambung ulang VTS setelah restart gagal")
            return
        os._exit(0)

    asyncio.create_task(_do_restart())
    return {"ok": True, "message": "Server sedang restart..."}


from fastapi.responses import StreamingResponse

@app.get("/api/cam/mjpeg")
async def api_cam_mjpeg(fps: int = 24):
    ffmpeg_exe = _resolve_ffmpeg()
    target_fps = max(10, min(30, int(fps or 24)))
    cmd = [
        ffmpeg_exe, "-hide_banner", "-loglevel", "error",
        "-f", "dshow", "-framerate", str(target_fps),
        "-i", f"video={KAMERA_NAME}",
        "-vf", "scale=960:-2",
        "-q:v", "5", "-f", "mpjpeg", "-boundary_tag", "frame", "-"
    ]
    proc = await asyncio.create_subprocess_exec(
        *cmd,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )

    async def _stream():
        try:
            while True:
                if not proc.stdout:
                    break
                chunk = await proc.stdout.read(32768)
                if not chunk:
                    break
                yield chunk
        finally:
            if proc.returncode is None:
                try:
                    proc.terminate()
                except Exception:
                    pass

    return StreamingResponse(_stream(), media_type="multipart/x-mixed-replace; boundary=frame")

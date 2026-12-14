
import asyncio
import json
import time
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, HTMLResponse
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

HERE = Path("D:/MyProjects/ViLulu/assets/rekaman_lulu/studio/server.py").resolve().parent
STATIC_DIR = HERE / "static"
INPUT_DIR = BASE / "input"
INPUT_DIR.mkdir(parents=True, exist_ok=True)

app = FastAPI(title="Lulu Motion & Timeline Studio", version="1.0.0")
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

vts = VTSBridge()
_playback_task: asyncio.Task | None = None
_playback_state: dict[str, Any] = {"playing": False, "t": 0.0, "duration": 15.0}
_lip_cache: dict[str, list[dict[str, float]]] = {}


def sanitize_slug(name: str) -> str:
    clean = "".join(c if c.isalnum() or c in ("", "-") else "" for c in (name or "").strip().lower())
    while "" in clean:
        clean = clean.replace("", "")
    return clean.strip("") or "skenario_lulu"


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
    await vts.start()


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
    slug = sanitize_slug(nama)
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
                        triggered.add(kid)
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
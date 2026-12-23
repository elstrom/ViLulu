"""FastAPI web server hosting the OBS Browser Source Overlay and Operator Control Panel."""

from __future__ import annotations

import asyncio
import hmac
import os
import time
from contextlib import asynccontextmanager
from typing import Any

import json
import yaml
from fastapi import FastAPI, UploadFile, File, Form, WebSocket, WebSocketDisconnect, Header, HTTPException
from fastapi.responses import FileResponse
from fastapi import Request
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from core.scripts import config, start_all as system_manager
from core.engine.events import ChatEvent
from core.engine.orchestrator import ViLuluOrchestrator
from core.db.admin_db import get_gemini_tab_target
from core.rag.faq_cache import SemanticFAQCache
from core.stream_bridge import MockChatBridge
from core.telemetry.logger import get_logger
from core.tools.kuji_importer import build_kuji_catalog_entries, fetch_kuji_prizes

_log = get_logger("web.server")


def _web_log_path():
    from pathlib import Path
    return Path(config.MAIN_LOG_FILE_PATH).parent / "web.log"


class MuteRequest(BaseModel):
    muted: bool


class PauseRequest(BaseModel):
    paused: bool


class WhisperRequest(BaseModel):
    session_id: int = 0
    instruction: str


class PinRequest(BaseModel):
    product_id: str
    duration_seconds: int = config.OVERLAY_DEFAULT_PIN_DURATION_SECONDS


class SceneRequest(BaseModel):
    scene_name: str


class ExpressionRequest(BaseModel):
    emotion: str


class StockUpdateRequest(BaseModel):
    product_id: str
    stock: int | None = None
    delta: int | None = None


class AdminChatRequest(BaseModel):
    session_id: int = 0
    message: str


ADMIN_INBOX: list[dict[str, Any]] = []

class TikTokEventRequest(BaseModel):
    event_type: str = "chat"
    user_id: str
    username: str
    text: str = ""
    gift_name: str = ""
    gift_count: int = 1
    like_count: int = 1


class KujiImportRequest(BaseModel):
    name_or_url: str


class KujiSaveRequest(BaseModel):
    title: str
    prizes: list[dict[str, str]]


class DeleteSeriesRequest(BaseModel):
    series: str


class PersonaUpdateRequest(BaseModel):
    system_prompt: str
    safe_fallback_text: str
    forbidden_claims: list[str]


class TTSSettingsRequest(BaseModel):
    speed: float
    nfe_step: int
    ref_text: str


class GeminiTargetRequest(BaseModel):
    value: str

def create_web_app(
    orchestrator: ViLuluOrchestrator,
    manage_lifecycle: bool = True,
) -> FastAPI:
    """Create and configure the FastAPI application bound to a ViLuluOrchestrator."""

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        if manage_lifecycle:
            await orchestrator.start()
        try:
            yield
        finally:
            if manage_lifecycle:
                await orchestrator.stop()

    app = FastAPI(title=config.APP_TITLE, version=config.APP_VERSION, lifespan=lifespan)

    @app.middleware("http")
    async def _no_cache_dashboard_static(request, call_next):
        response = await call_next(request)
        if request.url.path.startswith("/dashboard-static"):
            response.headers["Cache-Control"] = "no-store"
        return response

    app.mount("/dashboard-static", StaticFiles(directory=str(config.WEB_DASHBOARD_DIR)), name="dashboard-static")
    app.mount("/assets", StaticFiles(directory=str(config.ASSETS_DIR)), name="assets")

    @app.get("/")
    @app.get("/dashboard")
    async def get_dashboard_page() -> FileResponse:
        return FileResponse(config.WEB_DASHBOARD_DIR / "index.html")

    @app.get("/live2d")
    @app.get("/avatar")
    async def get_live2d_page() -> FileResponse:
        return FileResponse(config.WEB_DIR / "live2d_viewer.html")

    @app.get("/api/presets")
    async def get_presets() -> FileResponse:
        return FileResponse(config.PROJECT_ROOT / "data" / "avatar" / "presets.json", media_type="application/json")

    @app.get("/api/health")
    async def get_health() -> dict[str, Any]:
        return {
            "app": config.APP_TITLE,
            "version": config.APP_VERSION,
            "running": orchestrator.state.is_running,
            "component_health": orchestrator.state.component_health,
            "catalog_count": len(orchestrator.retriever.get_all_products()),
        }

    @app.get("/api/system/status")
    async def get_system_status() -> dict[str, Any]:
        components = await asyncio.to_thread(system_manager.check_components)
        return {"ok": True, "components": components}

    @app.post("/api/web-log")
    async def post_web_log(req: dict[str, Any]) -> dict[str, Any]:
        lines = [str(x) for x in (req or {}).get("lines", [])][-2000:]
        path = _web_log_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return {"ok": True, "file": path.as_posix(), "lines": len(lines)}

    @app.get("/api/web-log")
    async def get_web_log():
        from fastapi.responses import PlainTextResponse
        path = _web_log_path()
        text = path.read_text(encoding="utf-8") if path.exists() else ""
        return PlainTextResponse(text, headers={"Cache-Control": "no-store"})

    @app.post("/api/system/start")
    async def post_system_start() -> dict[str, Any]:
        await asyncio.to_thread(system_manager.install_if_needed, True)
        components = await asyncio.to_thread(system_manager.start_all, True, True)
        problems = [f"{i["name"]}: {i["detail"]}" for i in components if not i["running"]]
        return {"ok": not problems, "components": components, "problems": problems}

    @app.post("/api/pipeline/start")
    async def post_pipeline_start(mode: str = "live_streaming") -> dict[str, Any]:
        # F1-01: mode dipilih dari Slint atau web. Default live_streaming agar perilaku lama tidak berubah.
        # Mode disimpan di admin.db (system_state) sebagai pengaturan terakhir.
        from core.db.admin_db import set_system_state
        if mode not in ("live_streaming", "content_recording"):
            return {"ok": False, "error": "mode tidak dikenal", "running": orchestrator.state.is_running}
        set_system_state("pipeline_mode", mode)
        if not orchestrator.state.is_running:
            await orchestrator.start()
        return {"ok": True, "mode": mode, "running": orchestrator.state.is_running}








    # F6-01 (dipulihkan): penanda timestamp rekaman dan beat.




    # F7-01 (dipulihkan): baca-saja untuk tab Rekam di web.
    @app.get("/api/content/sessions")
    async def get_content_sessions(limit: int = 50) -> dict[str, Any]:
        from core.content.views import list_sessions
        return {"ok": True, "sessions": await asyncio.to_thread(list_sessions, limit)}

    @app.get("/api/content/session/{session_id}/plan")
    async def get_content_plan(session_id: int) -> dict[str, Any]:
        from core.content.views import get_plan
        return {"ok": True, "items": await asyncio.to_thread(get_plan, session_id)}

    @app.get("/api/content/plan")
    async def get_active_plan() -> dict[str, Any]:
        from core.content.views import get_plan
        sid = getattr(orchestrator, "content_session_id", None)
        items = await asyncio.to_thread(get_plan, sid) if sid else []
        return {"ok": True, "id": sid, "items": items}

    @app.post("/api/content/session/{session_id}/activate")
    async def post_content_session_activate(session_id: int) -> dict[str, Any]:
        orchestrator.content_session_id = session_id
        if getattr(orchestrator, "llm", None) is not None:
            orchestrator.llm.content_session_id = session_id
        _log.info("[CONTENT] sesi aktif diganti ke id=%s", session_id)
        return {"ok": True, "id": session_id}

    @app.post("/api/content/plan/clear")
    async def post_active_plan_clear() -> dict[str, Any]:
        import sqlite3 as _sq
        sid = getattr(orchestrator, "content_session_id", None)
        if not sid:
            return {"ok": False, "deleted": 0}
        def _clear() -> int:
            with _sq.connect(str(config.ADMIN_DB_PATH)) as _c:
                return _c.execute("DELETE FROM content_plan_items WHERE session_id = ?", (sid,)).rowcount
        n = await asyncio.to_thread(_clear)
        _log.info("[PLAN] plan sesi %s dihapus (%d item)", sid, n)
        from core.content.plan_parser import bump_plan_rev
        bump_plan_rev()
        return {"ok": True, "deleted": n}


    @app.post("/api/content/session/{session_id}/plan/clear")
    async def post_content_plan_clear(session_id: int) -> dict[str, Any]:
        import sqlite3 as _sq
        def _clear() -> int:
            with _sq.connect(str(config.ADMIN_DB_PATH)) as _c:
                return _c.execute("DELETE FROM content_plan_items WHERE session_id = ?", (session_id,)).rowcount
        n = await asyncio.to_thread(_clear)
        _log.info("[PLAN] plan sesi %s dihapus (%d item)", session_id, n)
        return {"ok": True, "deleted": n}



    @app.post("/api/system/stop")
    async def post_system_stop() -> dict[str, Any]:
        components = await asyncio.to_thread(system_manager.stop_all, True, False)
        return {"ok": True, "components": components}

    @app.get("/api/state")
    async def get_state() -> dict[str, Any]:
        return orchestrator.build_dashboard_snapshot()

    @app.get("/api/catalog")
    async def get_catalog() -> dict[str, Any]:
        return {
            "products": orchestrator.retriever.get_all_products(),
            "scenes": list(config.OBS_SCENE_NAMES),
            "expressions": list(config.AVATAR_EXPRESSION_HOTKEYS.keys()),
        }

    @app.post("/api/catalog/webhook")
    async def post_catalog_webhook(products: list[dict[str, Any]]) -> dict[str, Any]:
        count = orchestrator.catalog_sync.apply_webhook_payload(products)
        return {"ok": True, "count": count}

    @app.post("/api/catalog/stock")
    async def post_catalog_stock(req: StockUpdateRequest) -> dict[str, Any]:
        all_products = orchestrator.retriever.get_all_products()
        updated_item: dict[str, Any] | None = None
        for item in all_products:
            if str(item["id"]).upper() == req.product_id.strip().upper():
                current_stock = int(item["stock"])
                new_stock = req.stock if req.stock is not None else max(0, current_stock + (req.delta or 0))
                item["stock"] = max(0, int(new_stock))
                updated_item = item
                break
        if updated_item is None:
            return {"ok": False, "error": f"Unknown product_id: {req.product_id}"}
        orchestrator.catalog_sync.apply_webhook_payload(all_products)
        return {"ok": True, "product_id": updated_item["id"], "stock": updated_item["stock"]}

    @app.post("/api/catalog/search_kuji")
    async def post_search_kuji(req: KujiImportRequest) -> dict[str, Any]:
        try:
            url, title, cover_url, prizes = await fetch_kuji_prizes(req.name_or_url)
            return {
                "ok": True,
                "url": url,
                "title": title.split("|")[0].strip(),
                "cover_image_url": cover_url,
                "prizes": prizes,
            }
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    @app.post("/api/catalog/save_kuji")
    async def post_save_kuji(req: KujiSaveRequest) -> dict[str, Any]:
        existing = orchestrator.retriever.get_all_products()
        added = build_kuji_catalog_entries(existing, req.title, req.prizes, 0, 1)
        if added:
            orchestrator.catalog_sync.apply_webhook_payload(existing + added)
        return {"ok": True, "added_count": len(added)}

    @app.post("/api/catalog/delete_series")
    async def delete_catalog_series(req: DeleteSeriesRequest) -> dict[str, Any]:
        target = req.series.strip().lower()
        existing = orchestrator.retriever.get_all_products()
        filtered = [
            p for p in existing
            if str((p.get("specs") or {}).get("seri", "Produk Lainnya")).strip().lower() != target
        ]
        orchestrator.catalog_sync.apply_webhook_payload(filtered)
        return {"ok": True, "count": len(filtered)}

    @app.delete("/api/catalog/{product_id}")
    async def delete_catalog_item(product_id: str) -> dict[str, Any]:
        existing = orchestrator.retriever.get_all_products()
        filtered = [p for p in existing if str(p.get("id", "")).upper() != product_id.strip().upper()]
        orchestrator.catalog_sync.apply_webhook_payload(filtered)
        return {"ok": True, "count": len(filtered)}

    @app.get("/api/settings/faq")
    async def get_faq_settings() -> dict[str, Any]:
        items = json.loads(config.FAQ_FILE_PATH.read_text(encoding="utf-8")) if config.FAQ_FILE_PATH.exists() else []
        return {"items": items}

    @app.post("/api/settings/faq")
    async def save_faq_settings(items: list[dict[str, Any]]) -> dict[str, Any]:
        config.FAQ_FILE_PATH.write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")
        orchestrator.faq_cache = SemanticFAQCache.from_disk(config.FAQ_FILE_PATH)
        return {"ok": True, "count": len(items)}

    @app.get("/api/settings/persona")
    async def get_persona_settings() -> dict[str, Any]:
        data = yaml.safe_load(config.PERSONA_YAML_PATH.read_text(encoding="utf-8"))
        return {
            "system_prompt": str(data.get("system_prompt", "")).strip(),
            "safe_fallback_text": str(data.get("guardrails", {}).get("safe_fallback_text", "")).strip(),
            "forbidden_claims": list(data.get("guardrails", {}).get("forbidden_claims", [])),
        }

    @app.post("/api/settings/persona")
    async def save_persona_settings(req: PersonaUpdateRequest) -> dict[str, Any]:
        data = yaml.safe_load(config.PERSONA_YAML_PATH.read_text(encoding="utf-8"))
        data["system_prompt"] = req.system_prompt.strip()
        data.setdefault("guardrails", {})
        data["guardrails"]["safe_fallback_text"] = req.safe_fallback_text.strip()
        data["guardrails"]["forbidden_claims"] = [c.strip() for c in req.forbidden_claims if c.strip()]
        config.PERSONA_YAML_PATH.write_text(yaml.safe_dump(data, allow_unicode=True, sort_keys=False), encoding="utf-8")
        config.PERSONA_LULU_SYSTEM_PROMPT = data["system_prompt"]
        config.OUTPUT_GUARD_SAFE_FALLBACK_TEXT = data["guardrails"]["safe_fallback_text"]
        config.MODERATION_FORBIDDEN_OUTPUT_CLAIMS = tuple(data["guardrails"]["forbidden_claims"])
        return {"ok": True}

    @app.get("/api/settings/gemini-target")
    async def get_gemini_target() -> dict[str, Any]:
        return {"value": get_gemini_tab_target()}

    @app.post("/api/settings/gemini-target")
    async def save_gemini_target(req: GeminiTargetRequest) -> dict[str, Any]:
        value = orchestrator.apply_gemini_tab_target(req.value)
        return {"ok": True, "value": value}
    @app.get("/api/settings/tts")
    async def get_tts_settings() -> dict[str, Any]:
        return {
            "engine": config.TTS_ACTIVE_ENGINE,
            "speed": config.F5_TTS_SPEED,
            "nfe_step": config.F5_TTS_NFE_STEP,
            "ref_text": config.F5_TTS_REF_TEXT,
        }

    @app.post("/api/settings/tts")
    async def post_tts_settings(req: TTSSettingsRequest) -> dict[str, Any]:
        config.F5_TTS_SPEED = max(0.5, min(2.0, float(req.speed)))
        config.F5_TTS_NFE_STEP = max(8, min(64, int(req.nfe_step)))
        config.F5_TTS_REF_TEXT = req.ref_text.strip() or config.F5_TTS_REF_TEXT
        data = yaml.safe_load(config.PERSONA_YAML_PATH.read_text(encoding="utf-8")) or {}
        data["tts"] = {
            "speed": config.F5_TTS_SPEED,
            "nfe_step": config.F5_TTS_NFE_STEP,
            "ref_text": config.F5_TTS_REF_TEXT,
        }
        config.PERSONA_YAML_PATH.write_text(
            yaml.safe_dump(data, allow_unicode=True, sort_keys=False),
            encoding="utf-8",
        )
        return {
            "ok": True,
            "speed": config.F5_TTS_SPEED,
            "nfe_step": config.F5_TTS_NFE_STEP,
            "ref_text": config.F5_TTS_REF_TEXT,
        }

    @app.post("/api/settings/tts/upload_sample")
    async def upload_tts_sample(
        audio: UploadFile = File(...),
        ref_text: str = Form(""),
    ) -> dict[str, Any]:
        """Decode browser audio (webm/wav/ogg) via ffmpeg, trim silence, and save 24kHz WAV for F5-TTS."""
        import librosa
        import numpy as np
        import soundfile as sf
        from core.audio.tts_base import decode_audio_bytes_to_pcm

        try:
            contents = await audio.read()
            ext = (audio.filename or "sample.webm").rsplit(".", 1)[-1].lower()
            input_fmt = ext if ext in {"webm", "ogg", "wav", "mp3", "mp4"} else "webm"
            pcm_bytes = await decode_audio_bytes_to_pcm(contents, input_format=input_fmt)
            y = np.frombuffer(pcm_bytes, dtype=np.int16).astype(np.float32) / 32768.0

            trimmed, _ = librosa.effects.trim(y, top_db=20)
            if len(trimmed) == 0:
                return {"ok": False, "error": "Audio kosong atau terlalu hening."}

            config.F5_TTS_REF_AUDIO_PATH.parent.mkdir(parents=True, exist_ok=True)
            await asyncio.to_thread(sf.write, str(config.F5_TTS_REF_AUDIO_PATH), trimmed, config.AUDIO_SAMPLE_RATE)

            detected_text = ref_text.strip()
            if not detected_text:
                try:
                    import torch
                    from transformers import WhisperForConditionalGeneration, WhisperProcessor

                    def _transcribe_wav(wav_path: str) -> str:
                        audio_arr, sr = sf.read(wav_path, dtype="float32")
                        if getattr(audio_arr, "ndim", 1) > 1:
                            audio_arr = audio_arr.mean(axis=-1)
                        if sr != 16000:
                            audio_arr = librosa.resample(audio_arr, orig_sr=sr, target_sr=16000)
                        model_id = "openai/whisper-large-v3-turbo"
                        proc = WhisperProcessor.from_pretrained(model_id, local_files_only=True)
                        mdl = WhisperForConditionalGeneration.from_pretrained(model_id, local_files_only=True).to("cuda")
                        inputs = proc(audio_arr, sampling_rate=16000, return_tensors="pt").input_features.to(device="cuda", dtype=mdl.dtype)
                        with torch.no_grad():
                            pred_ids = mdl.generate(inputs, language="indonesian", task="transcribe")
                        return proc.batch_decode(pred_ids, skip_special_tokens=True)[0].strip()

                    detected_text = await asyncio.to_thread(_transcribe_wav, str(config.F5_TTS_REF_AUDIO_PATH))
                    if not detected_text:
                        detected_text = config.F5_TTS_REF_TEXT
                except Exception as e:
                    _log.warning("Auto-transcribe fallback: %s", e)
                    detected_text = config.F5_TTS_REF_TEXT

            if detected_text:
                config.F5_TTS_REF_TEXT = detected_text
                data = yaml.safe_load(config.PERSONA_YAML_PATH.read_text(encoding="utf-8")) or {}
                data.setdefault("tts", {})
                data["tts"]["ref_text"] = detected_text
                config.PERSONA_YAML_PATH.write_text(
                    yaml.safe_dump(data, allow_unicode=True, sort_keys=False),
                    encoding="utf-8",
                )

            return {
                "ok": True,
                "duration_seconds": round(len(trimmed) / config.AUDIO_SAMPLE_RATE, 2),
                "ref_text": config.F5_TTS_REF_TEXT,
            }
        except Exception as exc:
            _log.exception("upload_tts_sample failed: %s", exc)
            return {"ok": False, "error": str(exc)}

    @app.post("/api/tiktok/event")
    async def post_tiktok_event(req: TikTokEventRequest) -> dict[str, Any]:
        bridge = orchestrator.bridges.get("tiktok")
        if hasattr(bridge, "handle_tiktok_event"):
            return await bridge.handle_tiktok_event(  # type: ignore[union-attr]
                event_type=req.event_type,
                user_id=req.user_id,
                username=req.username,
                text=req.text,
                gift_name=req.gift_name,
                gift_count=req.gift_count,
                like_count=req.like_count,
            )
        evt = ChatEvent(
            event_id=f"tt_api_{int(asyncio.get_running_loop().time() * 1000)}",
            platform="tiktok",
            user_id=req.user_id,
            username=req.username,
            text=req.text,
            event_type=req.event_type,
        )
        return await orchestrator.ingest_event(evt)

    @app.post("/api/control/mute")
    async def post_mute(req: MuteRequest) -> dict[str, Any]:
        orchestrator.state.is_muted = req.muted
        if req.muted:
            orchestrator.audio_router.flush_pending()
        return {"ok": True, "is_muted": orchestrator.state.is_muted}

    @app.post("/api/control/pause")
    async def post_pause(req: PauseRequest) -> dict[str, Any]:
        orchestrator.state.is_paused = req.paused
        if not req.paused:
            orchestrator.idle_manager.reset_cooldown()
        return {"ok": True, "is_paused": orchestrator.state.is_paused}

    @app.post("/api/control/clear_queue")
    async def post_clear_queue() -> dict[str, Any]:
        cleared = orchestrator.queue.clear()
        return {"ok": True, "cleared": cleared}

    @app.post("/api/control/whisper")
    async def post_whisper(req: WhisperRequest) -> dict[str, Any]:
        if req.session_id and getattr(orchestrator, "llm", None) is not None:
            orchestrator.llm.content_session_id = req.session_id  # plan instruksi ini ditulis ke sesi yang dipilih admin
        try:
            import sqlite3 as _sq
            with _sq.connect(str(config.ADMIN_DB_PATH)) as _c:
                _c.execute('CREATE TABLE IF NOT EXISTS admin_chat_log (id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL, source TEXT, message TEXT)')
                from core.content.sessions import ensure_schema as _ens
                _ens(_c)
                _c.execute('INSERT INTO admin_chat_log (ts, source, message, session_id) VALUES (?, ?, ?, ?)', (time.time(), 'admin_whisper', req.instruction, req.session_id or getattr(orchestrator, "content_session_id", None) or 0))
            _c.close()
        except Exception as _exc:
            _log.warning("gagal simpan bisikan admin: %s", _exc)
        try:
            from core.content.views import format_plan_block
            _text = format_plan_block(req.session_id) + req.instruction
            orchestrator.queue.enqueue_system_task(priority=0, text=_text, source="admin_whisper", whisper=_text)
            orchestrator.audio_router.flush_pending()
            _active = getattr(orchestrator, "_active_turn_task", None)
            if _active is not None and not _active.done():
                _active.cancel()
                _log.info("[WHISPER] bisikan admin memotong giliran aktif")
        except Exception as _exc:
            _log.warning("gagal masuk antrean bisikan: %s", _exc)
        return {"ok": True, "pending_whispers": list(orchestrator.state.pending_whispers)}

    @app.post("/api/admin/chat")
    async def post_admin_chat(
        req: AdminChatRequest,
        x_admin_token: str | None = Header(default=None),
    ) -> dict[str, Any]:
        expected = os.environ.get("VILULU_ADMIN_TOKEN", "").strip()
        if not expected:
            raise HTTPException(status_code=503, detail="VILULU_ADMIN_TOKEN belum diset di .env")
        if not x_admin_token or not hmac.compare_digest(x_admin_token.encode("utf-8"), expected.encode("utf-8")):
            raise HTTPException(status_code=401, detail="token admin tidak valid")
        ADMIN_INBOX.append({"ts": time.time(), "source": "admin_dashboard", "message": req.message})
        try:
            import sqlite3 as _sq
            with _sq.connect(str(config.ADMIN_DB_PATH)) as _c:
                _c.execute('CREATE TABLE IF NOT EXISTS admin_chat_log (id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL, source TEXT, message TEXT)')
                from core.content.sessions import ensure_schema as _ens
                _ens(_c)
                _c.execute('INSERT INTO admin_chat_log (ts, source, message, session_id) VALUES (?, ?, ?, ?)', (time.time(), 'admin_dashboard', req.message, req.session_id or getattr(orchestrator, "content_session_id", None) or 0))
            _c.close()
        except Exception as _exc:
            _log.warning('gagal simpan chat admin: %s', _exc)
        _log.info("admin chat masuk (%d karakter)", len(req.message))
        return {"ok": True, "queued": len(ADMIN_INBOX)}
    @app.get("/api/admin/history")
    async def get_admin_history(limit: int = 100, session_id: int = 0) -> dict[str, Any]:
        session_id = session_id or getattr(orchestrator, "content_session_id", None) or 0
        import sqlite3 as _sq
        rows: list[dict[str, Any]] = []
        try:
            with _sq.connect(str(config.ADMIN_DB_PATH)) as _c:
                _c.row_factory = _sq.Row
                for r in _c.execute("SELECT id, ts, source, message FROM admin_chat_log WHERE session_id = ? ORDER BY id DESC LIMIT ?", (session_id, max(1, min(limit, 500)))):
                    rows.append(dict(r))
        except Exception as _exc:
            _log.warning("gagal baca riwayat admin: %s", _exc)
        return {"ok": True, "items": rows}

    @app.post("/api/content/sessions")
    async def post_content_session_create(name: str = "Sesi baru") -> dict[str, Any]:
        from core.content.sessions import create_session
        sid = await asyncio.to_thread(create_session, name)
        if sid is not None:
            orchestrator.content_session_id = sid
            if getattr(orchestrator, "llm", None) is not None:
                orchestrator.llm.content_session_id = sid
        return {"ok": sid is not None, "id": sid}

    @app.post("/api/content/session/{session_id}/rename")
    async def post_content_session_rename(session_id: int, name: str) -> dict[str, Any]:
        from core.content.sessions import rename_session
        return {"ok": await asyncio.to_thread(rename_session, session_id, name)}

    @app.get("/api/cameras")
    async def get_cameras() -> dict[str, Any]:
        import subprocess
        import shutil
        ff = shutil.which("ffmpeg")
        if not ff or not os.path.exists(ff):
            _log.error("[WEBCAM] ffmpeg not found in PATH; camera list will be empty")
            return {"ok": True, "cameras": []}
        try:
            proc = subprocess.run([ff, "-hide_banner", "-list_devices", "true", "-f", "dshow", "-i", "dummy"], capture_output=True, text=True, timeout=15,
                                  creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            out = (proc.stderr or "") + (proc.stdout or "")
        except subprocess.TimeoutExpired:
            _log.error("[WEBCAM] ffmpeg camera list timed out after 15s")
            return {"ok": False, "cameras": []}
        except Exception as _exc:
            _log.error("[WEBCAM] Failed to enumerate cameras: %s", _exc, exc_info=True)
            return {"ok": False, "cameras": []}
        cams: list[str] = []
        for line in out.splitlines():
            if "(video)" in line and line.count('"') >= 2:
                name = line.split('"')[1]
                if name and name not in cams:
                    cams.append(name)
        return {"ok": True, "cameras": cams}

    @app.post("/api/camera/snapshot")
    async def post_camera_snapshot() -> dict[str, Any]:
        from datetime import datetime
        from core.obs.snapshot import save_source_screenshot
        out_dir = config.DATA_DIR / "snapshots"
        out_dir.mkdir(parents=True, exist_ok=True)
        target = (out_dir / datetime.now().strftime("cam_%Y%m%d_%H%M%S.jpg")).resolve()
        try:
            await save_source_screenshot("Lulu_Cam_Meja", target.as_posix())
        except Exception as _exc:
            _log.error("[WEBCAM] Failed to capture camera snapshot: %s", _exc, exc_info=True)
            raise HTTPException(status_code=502, detail=f"gagal ambil foto: {_exc}")
        return {"ok": True, "file": target.as_posix()}

    @app.post("/api/vision/state")
    async def post_vision_state(req: dict[str, Any]) -> dict[str, Any]:
        app.state.vision_on = bool((req or {}).get("on"))
        from core.db.admin_db import set_system_state
        set_system_state("vision_on", "1" if app.state.vision_on else "0")
        _log.info("vision %s", "ON" if app.state.vision_on else "OFF")
        return {"ok": True, "vision_on": app.state.vision_on}

    @app.get("/api/vision/state")
    async def get_vision_state() -> dict[str, Any]:
        from core.db.admin_db import get_system_state
        return {"ok": True, "vision_on": get_system_state("vision_on", "0").strip() in ("1", "true", "on")}

    @app.get("/api/vts_frame.jpg")
    async def get_vts_frame():
        from fastapi.responses import FileResponse, Response
        f=config.ASSETS_DIR/"vts_live"/"frame.jpg"
        if not f.exists():
            return Response(status_code=404)
        return FileResponse(str(f), media_type="image/jpeg", headers={"Cache-Control":"no-store"})

    @app.get("/api/vts_stream.mjpg")
    async def get_vts_stream():
        import subprocess
        import shutil
        from fastapi.responses import StreamingResponse, JSONResponse
        ff = shutil.which("ffmpeg")
        if not ff or not os.path.exists(ff):
            _log.error("[VTS-STREAM] ffmpeg not found in PATH; VTS stream will be unavailable")
            return JSONResponse({"error": "ffmpeg not available"}, status_code=503)
        cmd = [ff, "-hide_banner", "-loglevel", "error", "-f", "dshow", "-rtbufsize", "64M", "-i", "video=VTubeStudioCam", "-vf", "fps=15,scale=640:-1", "-q:v", "6", "-f", "mpjpeg", "-boundary_tag", "frame", "pipe:1"]
        try:
            proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except Exception as exc:
            _log.error("[VTS-STREAM] Failed to start ffmpeg process: %s", exc, exc_info=True)
            return JSONResponse({"error": str(exc)}, status_code=500)
        def gen():
            try:
                while True:
                    chunk = proc.stdout.read(4096)
                    if not chunk:
                        break
                    yield chunk
            except Exception as exc:
                _log.error("[VTS-STREAM] Generator error: %s", exc, exc_info=True)
                raise
            finally:
                proc.kill()
                # Log any stderr output from ffmpeg
                stderr_data = proc.stderr.read()
                if stderr_data:
                    stderr_text = stderr_data.decode("utf-8", "replace").strip()
                    if stderr_text:
                        _log.error("[VTS-STREAM] ffmpeg stderr: %s", stderr_text)
        try:
            return StreamingResponse(gen(), media_type="multipart/x-mixed-replace; boundary=frame", headers={"Cache-Control": "no-store"})
        except Exception as e:
            _log.error("[VTS-STREAM] StreamingResponse error: %s", e, exc_info=True)
            return JSONResponse({"error": str(e)}, status_code=500)

    @app.post("/api/expression")
    async def post_expression(req: dict[str, Any]) -> dict[str, Any]:
        """Trigger expression and/or motion via VTS hotkeys and/or ExpressionPlayer presets.
        Body: {"emotion": "happy", "hold": true} or {"motion": "wave_hand"}
        """
        emotion = (req or {}).get("emotion")
        motion = (req or {}).get("motion")
        hold = bool((req or {}).get("hold", False))
        
        if not emotion and not motion:
            return {"ok": False, "error": "Provide 'emotion' or 'motion'"}
        
        results = {"ok": True, "emotion": None, "motion": None}
        
        if emotion:
            emotion = str(emotion).strip().lower()
            _log.info("[EXPR-API] Trigger expression: %r (hold=%s)", emotion, hold)
            # 1. Trigger VTS hotkey if mapped
            hotkey = config.AVATAR_EXPRESSION_HOTKEYS.get(emotion)
            if hotkey:
                _log.info("[EXPR-API] Sending VTS hotkey: %r for emotion=%r", hotkey, emotion)
                sent = await orchestrator.vts_client.trigger_hotkey(hotkey)
                _log.info("[EXPR-API] VTS hotkey sent: %s", sent)
                results["emotion"] = {"name": emotion, "hotkey": hotkey, "sent": sent}
            else:
                _log.warning("[EXPR-API] No VTS hotkey for emotion=%r (available: %s)", emotion, list(config.AVATAR_EXPRESSION_HOTKEYS.keys()))
                results["emotion"] = {"name": emotion, "hotkey": None, "sent": False}
            
            # 2. Also trigger ExpressionPlayer preset (works via params even without VTS hotkey)
            # PRESETS is a module-level variable in expression_player, not an instance attribute
            from core.avatar.expression_player import PRESETS as EXPRESSION_PRESETS
            if emotion in EXPRESSION_PRESETS or emotion == "neutral":
                orchestrator.expression_player.trigger(emotion)
                _log.info("[EXPR-API] ExpressionPlayer triggered: %r", emotion)
                if "emotion" in results and isinstance(results["emotion"], dict):
                    results["emotion"]["preset_triggered"] = True
                else:
                    results["emotion"] = {"name": emotion, "preset_triggered": True}
            else:
                _log.warning("[EXPR-API] ExpressionPlayer preset not found for: %r", emotion)
        
        if motion:
            motion = str(motion).strip().lower()
            _log.info("[EXPR-API] Trigger motion: %r", motion)
            hotkey = config.AVATAR_MOTION_HOTKEYS.get(motion)
            if hotkey:
                sent = await orchestrator.vts_client.trigger_hotkey(hotkey)
                _log.info("[EXPR-API] Motion hotkey sent: %s (hotkey=%r)", sent, hotkey)
                results["motion"] = {"name": motion, "hotkey": hotkey, "sent": sent}
            else:
                _log.warning("[EXPR-API] No VTS hotkey for motion=%r (available: %s)", motion, list(config.AVATAR_MOTION_HOTKEYS.keys()))
                results["motion"] = {"name": motion, "hotkey": None, "sent": False}
        
        # Mirror to browser Live2D viewer
        try:
            from core.agent.live2d_bridge import broadcast_event
            if emotion:
                await broadcast_event("expression", {"emotion": emotion, "hold": hold})
            if motion:
                await broadcast_event("motion", {"motion": motion})
        except Exception as exc:
            _log.error("[EXPR-API] Browser broadcast failed: %s", exc, exc_info=True)
        
        return results

    @app.post("/api/debug/client_log")
    async def post_client_log(request: Request) -> dict[str, Any]:
        body = await request.body()
        _log.info("[CLIENT] %s", body.decode("utf-8", "replace")[:500])
        return {"ok": True}

    @app.websocket("/ws/dashboard")
    async def ws_dashboard(ws: WebSocket) -> None:
        await ws.accept()
        orchestrator.overlay_hub.register_dashboard(ws)
        import logging as _lgd; _lgd.getLogger('ViLulu.web.server').info('[WS-DASH] connect clients=%d', len(orchestrator.overlay_hub._dashboard_clients))
        try:
            await ws.send_json({"type": "dashboard_state", **orchestrator.build_dashboard_snapshot()})
            while True:
                await ws.receive_text()
        except WebSocketDisconnect:
            pass
        except Exception as exc:
            _log.debug("Dashboard WebSocket closed (%s)", exc)
        finally:
            orchestrator.overlay_hub.unregister_dashboard(ws)
            import logging as _lgd; _lgd.getLogger('ViLulu.web.server').info('[WS-DASH] disconnect clients=%d', len(orchestrator.overlay_hub._dashboard_clients))

    @app.websocket("/ws/live2d")
    async def ws_live2d(ws: WebSocket) -> None:
        await ws.accept()
        import asyncio
        import websockets
        try:
            async with websockets.connect("ws://127.0.0.1:8765", ping_interval=20, max_size=None) as up:
                async def _up_to_browser():
                    async for msg in up:
                        await ws.send_text(msg if isinstance(msg, str) else msg.decode("utf-8"))
                async def _browser_to_up():
                                    while True:
                                        txt = await ws.receive_text()
                                        _log.info("[EXPR-PROXY] browser->bridge %s", txt[:300])
                                        # Also trigger VTS for expression messages from dashboard
                                        try:
                                            data = json.loads(txt)
                                            if isinstance(data, dict) and data.get("type") == "expression":
                                                emotion = (data.get("payload") or {}).get("emotion")
                                                hold = bool((data.get("payload") or {}).get("hold", False))
                                                if emotion:
                                                    _log.info("[EXPR-WS] Dashboard expression received: %r (hold=%s)", emotion, hold)
                                                    # Trigger VTS hotkey if mapped
                                                    hotkey = config.AVATAR_EXPRESSION_HOTKEYS.get(str(emotion).strip().lower())
                                                    if hotkey:
                                                        await orchestrator.vts_client.trigger_hotkey(hotkey)
                                                    # Also trigger ExpressionPlayer preset
                                                    emotion_str = str(emotion).strip().lower()
                                                    from core.avatar.expression_player import PRESETS as EXPRESSION_PRESETS
                                                    if emotion_str in EXPRESSION_PRESETS or emotion_str == "neutral":
                                                        orchestrator.expression_player.trigger(emotion_str)
                                                    # Broadcast to browser Live2D viewer (the bridge will also relay)
                                                    from core.agent.live2d_bridge import broadcast_event
                                                    await broadcast_event("expression", {"emotion": emotion, "hold": hold})
                                        except Exception as exc:
                                            _log.error("[EXPR-WS] Failed to process expression: %s", exc, exc_info=True)
                                        await up.send(txt)
                tasks = [asyncio.ensure_future(_up_to_browser()), asyncio.ensure_future(_browser_to_up())]
                await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
                for t in tasks:
                    t.cancel()
        except WebSocketDisconnect:
            pass
        except Exception as exc:
            _log.debug("Live2D proxy closed (%s)", exc)

    return app

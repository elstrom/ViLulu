"""7-Layer Asynchronous Streaming Orchestrator for Project ViLulu."""

from __future__ import annotations

import asyncio
import json
import time
from typing import Any

from core.scripts import config
from core.audio import AudioPhraseCache, AudioRouter, AdaptiveTextChunker, TTSEngineBase, create_tts_engine
from core.avatar.expression_player import ExpressionPlayer
from core.avatar.expression_timeline import ExpressionTimeline
from core.avatar.expression_tags import ExprCue, ExpressionTagStream, ParamCue, SessionChatCue, split_stream

def _items_from_ordered(parts: list) -> list:
    items = []
    buf = []
    for kind, text in parts:
        if kind == "text":
            buf.append(text)
        elif text:
            if buf:
                items.append("".join(buf))
                buf = []
            items.append(ExprCue(text.lower()))
    if buf:
        items.append("".join(buf))
    return items
from core.avatar import VTSClient
from core.obs import OBSClient
from core.tools import AvatarToolbox
from core.agent.live2d_bridge import (
    WebBridgeSink,
    start_bridge_task,
    stop_bridge_server,
)
from core.avatar.lipsync import analyze_pcm_frames, vokal_otomatis
from core.avatar.motion_director import CompositeSink, MotionDirector
from core.engine.chat_store import ChatPriorityQueue
from core.engine.event_bus import EventBus
from core.engine.events import ChatEvent, QueuedTask, ToolCallRequest
from core.engine.idle_manager import IdleAutoPitchManager
from core.engine.state_manager import StateManager
from core.db.admin_db import get_gemini_tab_target, set_gemini_tab_target
from core.llm import AsyncToolRouter, GeminiWebRelayClient, KVCachePromptBuilder, SessionMemory
from core.moderation import InputModerationFilter, OutputModerationGuard
from core.obs import OverlayBroadcastHub
from core.rag import CatalogSyncService, HybridCatalogRetriever, SemanticFAQCache
from core.stream_bridge import MockChatBridge, StreamBridgeBase, TikTokChatBridge, create_stream_bridges
from core.telemetry import LatencySpan, LatencyTracker, SessionAnalytics, SessionFileLogger, get_logger
from core.telemetry.logger import StepTimer
from core.tools import ExternalToolbox

_log = get_logger("core.orchestrator")


def _split_first_sentence(text: str) -> tuple[str, str]:
    # Pisah kalimat pertama (diakhiri . ! ? lalu spasi) dari sisa teks.
    for idx, ch in enumerate(text):
        if ch in '.!?' and idx + 1 < len(text) and text[idx + 1] == ' ':
            return text[: idx + 1], text[idx + 2 :]
    return text, ''


class ViLuluOrchestrator:
    """Coordinates STT-free chat ingest, RAG, LFM3 streaming, chunked TTS, VTS, and OBS."""

    def __init__(
        self,
        persist_logs: bool = True,
        enable_bridges: bool = True,
        enable_external_ws: bool = True,
        tts_engine: TTSEngineBase | None = None,
        audio_router: AudioRouter | None = None,
        mode: str = "live",
    ) -> None:
        # mode: "live" (stream dengan penonton) atau "content_recording" (rekam terarah, tanpa idle pitch).
        self.mode = mode
        self.content_session_id: int | None = None  # F2-01: id sesi rekam di content_sessions
        self.state = StateManager()
        self.analytics = SessionAnalytics(persist_logs=persist_logs)
        self.session_logger = SessionFileLogger(enabled=persist_logs)
        self.latency_tracker = LatencyTracker(persist_logs=persist_logs)
        self._playback_lock = asyncio.Lock()
        self._active_turn_task: asyncio.Task[dict[str, Any]] | None = None
        self._active_turn_priority: int | None = None
        self.event_bus = EventBus()
        self.queue = ChatPriorityQueue()
        self.idle_manager = IdleAutoPitchManager(self.state, self.queue)

        self.input_filter = InputModerationFilter()
        self.output_guard = OutputModerationGuard()

        self.retriever = HybridCatalogRetriever.from_disk()
        self.faq_cache = SemanticFAQCache.from_disk(config.FAQ_FILE_PATH)
        self.catalog_sync = CatalogSyncService(self.retriever)

        self.memory = SessionMemory()
        self.prompt_builder = KVCachePromptBuilder()
        self.llm = GeminiWebRelayClient(tab_target=get_gemini_tab_target())
        self.llm.recording_mode = self.mode == "content_recording"  # F5-01: frame vision hanya saat diminta admin
        self.tool_router = AsyncToolRouter(self.analytics)

        self.tts_engine = tts_engine or create_tts_engine(config.TTS_ACTIVE_ENGINE)
        self.fallback_tts: TTSEngineBase | None = (
            create_tts_engine(config.TTS_FALLBACK_ENGINE)
            if config.TTS_FALLBACK_ENGINE and config.TTS_FALLBACK_ENGINE != self.tts_engine.name
            else None
        )
        self.phrase_cache = AudioPhraseCache()
        self.audio_router = audio_router or AudioRouter(self.state)
        self.vts_client = VTSClient(self.state)
        self.web_sink = WebBridgeSink()
        self.motion_director = MotionDirector(CompositeSink(self.vts_client, self.web_sink))
        self.expression_player = ExpressionPlayer(self.motion_director)
        self.expression_timeline = ExpressionTimeline(self.motion_director)
        self._expr_pending = []
        self._expr_last_text = None
        self.obs_client = OBSClient(self.state)

        self.overlay_hub = OverlayBroadcastHub()

        async def _audio_listener(pcm_bytes: bytes, sample_rate: int, text: str | None = None, start_ts: float | None = None) -> None:
            await self.overlay_hub.broadcast_audio_pcm(pcm_bytes, sample_rate)
            if not pcm_bytes:
                return
            # Analyze the chunk once, then schedule the frame timeline so the mouth
            # follows each syllable instead of holding one level for the whole clause.
            frames = vokal_otomatis(text, pcm_bytes, sample_rate) if text else analyze_pcm_frames(pcm_bytes, sample_rate)
            if start_ts is None:
                start_ts = time.monotonic() + 0.40
            self.motion_director.feed_frames(frames, start_ts=start_ts)
            self.motion_director.push_body_segments(start_ts, len(pcm_bytes) / float(sample_rate * 2))
            if text and text != self._expr_last_text:
                self._expr_last_text = text
                idx = next((i for i, (_t, _c) in enumerate(self._expr_pending) if _t == text), -1)
                if idx < 0:
                    if self._expr_pending:
                        _log.warning('[EXP] teks klausa tidak ada di antrean: %r', text[:40])
                else:
                    cues = self._expr_pending[idx][1]
                    del self._expr_pending[: idx + 1]
                    _log.info('[EXP] klausa cocok: %d tag dijadwalkan', len(cues))
                    for name in cues:
                        self.expression_timeline.push(start_ts, name, start_ts + len(pcm_bytes) / float(sample_rate * 2))

        self.audio_router.set_pcm_listener(_audio_listener)
        self.audio_router.set_on_flush(lambda: (self.motion_director.clear_timeline(), self._expr_pending.clear(), self.expression_timeline.clear(), setattr(self.audio_router, '_played_until', 0.0)))

        self.external_tools = ExternalToolbox()

        self._register_tools()

        self._enable_bridges = enable_bridges
        self._enable_external_ws = enable_external_ws
        self.bridges: dict[str, StreamBridgeBase] = (
            create_stream_bridges(config.STREAM_ACTIVE_PLATFORMS, self.ingest_event)
            if enable_bridges
            else {}
        )
        if "tiktok" in self.bridges and isinstance(self.bridges["tiktok"], TikTokChatBridge):
            self.bridges["tiktok"]._session_logger = self.session_logger
        self._worker_task: asyncio.Task[None] | None = None
        self._idle_task: asyncio.Task[None] | None = None
        self._plan_task = None
        self._plan_driver_last_at: float = 0.0
        self._dashboard_push_task: asyncio.Task[None] | None = None

    def _register_tools(self) -> None:
        self.tool_router.register("web_search", self.external_tools.web_search)
        self.tool_router.register("search_anime", self.external_tools.search_anime)
        self.avatar_tools = AvatarToolbox(self.state, self.vts_client)
        self.tool_router.register("trigger_expression", self.avatar_tools.trigger_expression)
        self.tool_router.register("play_animation", self.avatar_tools.play_animation)

    async def start(self, start_workers: bool = True, wait_warmup: bool = False) -> None:
        """Start background services, caches, bridges, and main pipeline worker."""
        if self.state.is_running:
            return
        self.state.is_running = True
        # TTS warm-up dijadwalkan paling awal, sebelum cek LLM dan bridge, supaya tidak menunggu setup LLM.
        if wait_warmup:
            await self.tts_engine.warm_up()
        else:
            asyncio.create_task(self.tts_engine.warm_up(), name="tts_warmup")
        self.state.set_health("rag", f"ready ({len(self.retriever.get_all_products())} items)")

        self.phrase_cache.load_from_disk()
        self.audio_router.start()
        self.catalog_sync.start()
        if self._enable_external_ws:
            self.vts_client.start()
            self.obs_client.start()
        # The motion director drives both VTube Studio and the browser viewer, so it
        # always runs; only the sinks are optional.
        self.motion_director.start()
        if config.LIVE2D_BRIDGE_ENABLED:
            await start_bridge_task(config.LIVE2D_BRIDGE_HOST, config.LIVE2D_BRIDGE_PORT)
            self.state.set_health("avatar", f"live2d bridge ws://{config.LIVE2D_BRIDGE_HOST}:{config.LIVE2D_BRIDGE_PORT}")

        ok, latency_ms, _models = await self.llm.check_health()
        if ok:
            self.state.set_health("llm", f"{config.LLM_PROVIDER} connected ({latency_ms} ms)")
            if wait_warmup:
                await self._prewarm_llm_safe()
            else:
                asyncio.create_task(self._prewarm_llm_safe(), name="llm_prewarm")
        else:
            self.state.set_health("llm", f"{config.LLM_PROVIDER} unreachable")

        # OfV default di setiap start (live maupun rekam). OnV harus dinyalakan admin.
        from core.db.admin_db import set_system_state
        set_system_state("vision_on", "0")
        set_system_state("vision_once", "0")
        _log.info("[VISION] reset OfV saat start mode=%s", self.mode)
        if self.mode == "content_recording" and self.content_session_id is None:
            from core.content.sessions import open_content_session
            self.content_session_id = open_content_session()
            _log.info("[CONTENT] sesi rekam dibuka: id=%s", self.content_session_id)
            self.llm.content_session_id = self.content_session_id
        if start_workers:
            for bridge in self.bridges.values():
                bridge.start()
            if self.bridges:
                self.state.set_health("stream_bridge", f"active ({', '.join(self.bridges)})")

            self._worker_task = asyncio.create_task(self._worker_loop(), name="orchestrator_worker")
            if config.IDLE_AUTO_PITCH_ENABLED and self.mode == "live":  # rekam terarah: tanpa pesan idle
                self._idle_task = asyncio.create_task(self._idle_loop(), name="idle_auto_pitch")
            if self.mode == "content_recording":
                self._plan_task = asyncio.create_task(self._plan_driver_loop(), name="plan_driver")
            self._dashboard_push_task = asyncio.create_task(self._dashboard_loop(), name="dashboard_push")
        _log.info("%s orchestrator started", config.APP_TITLE)

    def _plan_text_for_prompt(self) -> str:
        # F4-01: plan sesi rekam untuk bagian dinamis prompt. Kosong di mode live.
        if self.mode != "content_recording" or self.content_session_id is None:
            return ""
        from core.content.plan_parser import load_plan_text
        return load_plan_text(self.content_session_id)

    async def _prewarm_llm_safe(self) -> None:
        try:
            ms = await self.llm.prewarm()
            self.state.set_health("llm", f"{config.LLM_PROVIDER} warm ({ms} ms)")
        except Exception as exc:
            _log.warning("LLM prewarm warning (%s): %s", config.LLM_PROVIDER, exc)
            self.state.set_health("llm", f"{config.LLM_PROVIDER} degraded")

    def apply_gemini_tab_target(self, value: str) -> str:
        clean = set_gemini_tab_target(value)
        if isinstance(self.llm, GeminiWebRelayClient):
            self.llm.set_tab_target(clean)
        return clean
    async def stop(self) -> None:
        """Gracefully stop workers, bridges, WebSocket clients, and audio router."""
        self.state.is_running = False
        if self.content_session_id is not None:
            from core.content.sessions import close_content_session
            close_content_session(self.content_session_id)
            self.llm.content_session_id = None
            self.content_session_id = None
        for task in (self._worker_task, self._idle_task, self._dashboard_push_task):
            if task is not None:
                task.cancel()
                try:
                    await task
                except asyncio.CancelledError:
                    pass
        self._worker_task = None
        self._idle_task = None
        self._dashboard_push_task = None

        for bridge in self.bridges.values():
            await bridge.stop()
        await self.motion_director.stop()
        if config.LIVE2D_BRIDGE_ENABLED:
            await stop_bridge_server()
        if self._enable_external_ws:
            await self.vts_client.stop()
            await self.obs_client.stop()
        await self.catalog_sync.stop()
        await self.audio_router.stop()
        await self.tts_engine.aclose()
        if self.fallback_tts is not None:
            await self.fallback_tts.aclose()
        await self.llm.aclose()
        _log.info("%s orchestrator stopped cleanly", config.APP_TITLE)

    async def ingest_event(self, event: ChatEvent) -> dict[str, Any]:
        """Accept incoming pure-text chat event, moderate pre-LLM, and enqueue by priority."""
        # F1-02: mode rekam tanpa penonton. Chat penonton ditolak; operator tetap diterima.
        if self.mode == "content_recording" and event.platform != "operator":
            _log.info("[DECISION: IGNORED] user=%s reason=content_recording_mode", event.username)
            return {"accepted": False, "reason": "content_recording_mode", "moderation_ms": 0.0}
        t0 = time.perf_counter()
        self.analytics.record_incoming()
        self.analytics.record_incoming_chat(event.username, event.text)
        self.state.has_viewer_activity = True
        self.state.touch_chat_activity()

        decision = self.input_filter.evaluate(event.text)
        mod_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        if not decision.allowed:
            self.analytics.record_blocked(decision.reason, event.username, event.text)
            self.session_logger.log_decision("IGNORED", decision.reason, event.platform, event.username, event.text)
            _log.info("[DECISION: IGNORED] user=%s reason=%s (%.2f ms)", event.username, decision.reason, mod_ms)
            return {"accepted": False, "reason": decision.reason, "moderation_ms": mod_ms}

        clean_event = ChatEvent(
            event_id=event.event_id,
            platform=event.platform,
            user_id=event.user_id,
            username=event.username,
            text=decision.sanitized_text,
            event_type=event.event_type,
            received_at=event.received_at,
        )
        status, task, expired = self.queue.enqueue(clean_event, bypass_cooldown=(event.platform == "operator"))
        if expired:
            for _ in range(expired):
                self.analytics.record_expired()
        if status == "enqueued":
            self.analytics.record_accepted()
            self.session_logger.log_decision("ANSWERED", "queued", event.platform, event.username, clean_event.text, task.priority if task else None)
            _log.info("[DECISION: ANSWERED] P%s user=%s mod=%.2f ms text='%s'", task.priority if task else "?", event.username, mod_ms, clean_event.text[:60])
        elif status == "deduplicated":
            self.analytics.record_accepted()
            self.analytics.record_deduplicated()
            self.session_logger.log_decision("ANSWERED", "deduplicated_merged", event.platform, event.username, clean_event.text, task.priority if task else None)
            _log.info("[DECISION: MERGED] user=%s merged=%d", event.username, task.merged_count if task else 1)
        elif status == "cooldown_dropped":
            self.analytics.record_cooldown_drop()
            self.session_logger.log_decision("IGNORED", "cooldown_dropped", event.platform, event.username, clean_event.text)
            _log.info("[DECISION: IGNORED] user=%s reason=cooldown_dropped", event.username)
        else:
            self.session_logger.log_decision("IGNORED", status, event.platform, event.username, clean_event.text)
            _log.info("[DECISION: IGNORED] user=%s reason=%s", event.username, status)

        return {
            "accepted": status in ("enqueued", "deduplicated"),
            "status": status,
            "task_id": task.task_id if task else None,
            "priority": task.priority if task else None,
            "moderation_ms": mod_ms,
        }

    def get_mock_bridge(self) -> MockChatBridge | None:
        bridge = self.bridges.get("mock")
        return bridge if isinstance(bridge, MockChatBridge) else None

    async def _worker_loop(self) -> None:
        while self.state.is_running:
            if self.state.is_paused or self.state.is_speaking:
                await asyncio.sleep(0.15)
                continue
            has_item = await self.queue.wait_for_item(timeout_seconds=0.5)
            if not has_item or self.state.is_paused:
                continue
            task, expired = self.queue.pop_ready()
            if expired:
                for _ in range(expired):
                    self.analytics.record_expired()
            if task is None:
                continue

            whisper = self.state.pop_whisper()
            if whisper:
                _log.info("[WHISPER-POP] bisikan diambil worker untuk task %s", task.task_id)
            if whisper and not task.whisper_instruction:
                task.whisper_instruction = whisper

            try:
                self.state.is_generating_turn = True
                self._active_turn_priority = task.priority
                self._active_turn_task = asyncio.create_task(self.process_task(task))
                await self._active_turn_task
            except asyncio.CancelledError:
                if self.state.is_running:
                    _log.info("[BARGE-IN] Active task %s cancelled for higher priority turn", task.task_id)
                else:
                    raise
            except Exception as exc:
                _log.error("Unhandled error processing task %s: %s", task.task_id, exc, exc_info=True)
            finally:
                self.queue.mark_done(task.task_id, status='skipped')
                self.state.is_generating_turn = False
                self._active_turn_task = None
                self._active_turn_priority = None

    async def _idle_loop(self) -> None:
        while self.state.is_running:
            await asyncio.sleep(config.IDLE_CHECK_INTERVAL_SECONDS)
            if not self.state.is_running:
                break
            self.idle_manager.maybe_enqueue_pitch(
                self.retriever.get_all_products(),
                recent_topic=self.memory.summary_text,
            )

    async def _plan_driver_loop(self) -> None:
        while self.state.is_running:
            await asyncio.sleep(1.0)
            if not self.state.is_running:
                break
            try:
                self._maybe_drive_plan()
            except Exception as exc:
                _log.warning("[PLAN-DRIVER] gagal: %s", exc)

    def _maybe_drive_plan(self) -> None:
        from core.content.akting import AKTING
        if not AKTING["on"] or self.mode != "content_recording":
            return
        if self.state.is_paused or self.state.is_speaking or self.state.audio_output_busy():
            return
        if len(self.queue) > 0 or self.state.is_generating_turn:
            return
        self.queue.enqueue_system_task(
            priority=config.PRIORITY_IDLE_PITCH,
            text="[AKTING-LANJUT] Lanjutkan akting sesuai instruksi admin di atas. Kalau semua langkah sudah selesai, tulis [AKTING:OFF] di luar [[SPEAK]].",
            source="akting_driver",
        )
        _log.info("[AKTING] lanjut otomatis dijadwalkan")

    async def _dashboard_loop(self) -> None:
        while self.state.is_running:
            await asyncio.sleep(config.WEB_DASHBOARD_PUSH_INTERVAL_SECONDS)
            if not self.state.is_running:
                break
            await self.overlay_hub.broadcast_dashboard_state(self.build_dashboard_snapshot())

    def build_dashboard_snapshot(self) -> dict[str, Any]:
        """Aggregate state, queue, latency KPIs, and analytics for the Operator Dashboard."""
        from core.content.plan_parser import PLAN_REV
        return {
            "state": self.state.to_dashboard_dict(),
            "queue": self.queue.snapshot(),
            "queue_size": len(self.queue),
            "latency": self.latency_tracker.summary(),
            "analytics": self.analytics.snapshot(),
            "audio_device": self.audio_router.device_name,
            "vb_cable_active": self.audio_router.is_vb_cable_active,
            "catalog_count": len(self.retriever.get_all_products()),
            "plan_rev": PLAN_REV[0],
            "plan_active": self.content_session_id,
        }

    async def _stream_clause_audio(
        self,
        text: str,
        span: LatencySpan,
        first_audio_event: asyncio.Event,
    ) -> None:
        t_tts0 = time.perf_counter()
        active_engine = self.tts_engine
        emitted_any = False

        async def _consume_engine(engine: TTSEngineBase) -> None:
            nonlocal emitted_any
            async for pcm_chunk in engine.stream_pcm(text):
                if not pcm_chunk:
                    continue
                if "tts_first_chunk_ms" not in span.durations_ms:
                    span.record_duration("tts_first_chunk_ms", (time.perf_counter() - t_tts0) * 1000.0)
                if not first_audio_event.is_set():
                    first_audio_event.set()
                    if span.ttfa_ms is None:
                        span.mark_ttfa()
                emitted_any = True
                await self.audio_router.enqueue_pcm(pcm_chunk, wait_finished=False)

        if self.fallback_tts is not None:
            try:
                await asyncio.wait_for(_consume_engine(active_engine), timeout=config.TTS_CHUNK_TIMEOUT_MS / 1000.0)
                return
            except Exception as exc:
                _log.warning("Primary TTS (%s) failed over (%r)", active_engine.name, exc)
                if not emitted_any:
                    await asyncio.wait_for(_consume_engine(self.fallback_tts), timeout=config.TTS_REQUEST_TIMEOUT_MS / 1000.0)
                return

        await asyncio.wait_for(_consume_engine(active_engine), timeout=config.TTS_REQUEST_TIMEOUT_MS / 1000.0)

    async def _consume_tts_clauses(
        self,
        clause_queue: asyncio.Queue[str | None],
        span: LatencySpan,
        context_products: list[dict[str, Any]],
        spoken_clauses: list[str],
        first_audio_event: asyncio.Event,
    ) -> None:
        """Synthesize clauses concurrently as they arrive, while queuing PCM in strict order."""
        allow_ungrounded = False
        pending_tasks: list[tuple[str, asyncio.Task[bytes]]] = []
        expr_cues: list = []

        def _mark_audio(pcm: bytes, clause_text: str) -> None:
            self._expr_pending.append((clause_text, list(expr_cues)))
            expr_cues.clear()

        async def _synth_task(clause_text: str) -> bytes:
            if self.fallback_tts is not None:
                try:
                    return await asyncio.wait_for(
                        self.tts_engine.synthesize_pcm(clause_text),
                        timeout=config.TTS_CHUNK_TIMEOUT_MS / 1000.0,
                    )
                except Exception as exc:
                    _log.warning("Primary TTS (%s) failed over (%r)", self.tts_engine.name, exc)
                    return await asyncio.wait_for(
                        self.fallback_tts.synthesize_pcm(clause_text),
                        timeout=config.TTS_REQUEST_TIMEOUT_MS / 1000.0,
                    )
            return await asyncio.wait_for(
                self.tts_engine.synthesize_pcm(clause_text),
                timeout=config.TTS_REQUEST_TIMEOUT_MS / 1000.0,
            )

        # Clause #1 streams PCM immediately for minimum TTFA; Clauses #2..N prefetch concurrently
        first_stream_task: asyncio.Task[None] | None = None
        try:
            while True:
                clause = await clause_queue.get()
                if isinstance(clause, ExprCue):
                    expr_cues.append(clause.name)
                    _log.info('[EXP] tag terbaca: %s (sebelum klausa ke-%d)', clause.name, len(spoken_clauses) + 1)
                    continue
                if isinstance(clause, ParamCue):
                    self._apply_cue(clause)
                    continue
                if clause is None:
                    break
                guard = self.output_guard.evaluate(
                    clause,
                    context_products=context_products,
                    allow_ungrounded_prices=allow_ungrounded,
                )
                final_text = guard.sanitized_text
                if not guard.allowed:
                    self.analytics.record_output_guard_block(guard.reason, clause)
                if not final_text:
                    continue

                spoken_clauses.append(final_text)
                self.state.last_lulu_speech_text = " ".join(spoken_clauses)
                await self.overlay_hub.broadcast_speech_subtitle(
                    self.state.last_lulu_speech_text,
                    self.state.current_expression,
                )
                if False:
                    first_stream_task = asyncio.create_task(
                        self._stream_clause_audio(final_text, span, first_audio_event)
                    )
                else:
                    self.audio_router.next_text = final_text
                    try:
                        pcm = await _synth_task(final_text)
                        _log.info("[TTS-PRINT] klausa=%d chars=%d pcm_bytes=%d est_sec=%.2f unix=%.3f", len(spoken_clauses), len(final_text), len(pcm), len(pcm) / 48000.0, __import__("time").time())
                    except Exception as exc:
                        _log.warning("TTS clause synthesis failed (%r) for: %s", exc, final_text[:60])
                        pcm = b''
                    if pcm:
                        if not first_audio_event.is_set():
                            first_audio_event.set()
                            if span.ttfa_ms is None:
                                span.mark_ttfa()
                        _mark_audio(pcm, final_text)
                        await self.audio_router.enqueue_pcm(pcm, wait_finished=False)

            if first_stream_task is not None:
                await first_stream_task
            for clause_text, task in pending_tasks:
                self.audio_router.next_text = clause_text
                try:
                    pcm = await task
                except Exception as exc:
                    _log.warning("TTS clause synthesis failed (%r) for: %s", exc, clause_text[:60])
                    continue
                if pcm:
                    if not first_audio_event.is_set():
                        first_audio_event.set()
                        if span.ttfa_ms is None:
                            span.mark_ttfa()
                    await self.audio_router.enqueue_pcm(pcm, wait_finished=False)
            await self.audio_router.wait_until_idle()
        finally:
            self._expr_pending.clear()
            self.expression_timeline.push(time.monotonic(), None)
            if first_stream_task is not None and not first_stream_task.done():
                first_stream_task.cancel()
            for _, task in pending_tasks:
                if not task.done():
                    task.cancel()

    def _apply_cue(self, cue) -> None:
        if isinstance(cue, ExprCue):
            self.expression_player.trigger(cue.name)
        elif isinstance(cue, ParamCue) and config.LLM_RAW_PARAM_ENABLED:
            self.expression_player.stop()
            self.motion_director.set_expression_override(cue.values)
            tok = object(); self._expr_token = tok; asyncio.get_running_loop().call_later(3.0, lambda t=tok: self.motion_director.clear_expression_override() if getattr(self, '_expr_token', None) is t else None)

    async def _soft_bridge_watcher(
        self,
        span: LatencySpan,
        first_token_event: asyncio.Event,
    ) -> None:
        if not config.AUDIO_BRIDGE_ENABLED:
            return
        try:
            await asyncio.wait_for(
                first_token_event.wait(),
                timeout=config.LLM_FIRST_TOKEN_SOFT_TIMEOUT_SECONDS,
            )
        except asyncio.TimeoutError:
            pcm = self.phrase_cache.get_bridge_hum_pcm()
            if pcm and not first_token_event.is_set():
                self.analytics.audio_bridge_hits += 1
                if span.ttfa_ms is None:
                    span.mark_ttfa()
                await self.audio_router.enqueue_pcm(pcm, wait_finished=False)

    async def process_task(self, task: QueuedTask) -> dict[str, Any]:
        """Execute a complete 7-layer streaming response cycle for one prioritized task."""
        span = self.latency_tracker.start_span(task.task_id, task.priority, task.source)
        step_timer = StepTimer(_log, task.task_id)

        # Layer 3: In-Memory Hybrid RAG + Semantic FAQ Cache (< 80 ms)
        t_rag0 = time.perf_counter()
        faq_hit = self.faq_cache.lookup(task.combined_text)
        rag_hits = self.retriever.search(task.combined_text, top_k=config.RAG_TOP_K_RESULTS)
        span.record_duration("hybrid_rag_ms", (time.perf_counter() - t_rag0) * 1000.0)
        step_timer.step("RAG_LOOKUP", f"hits={len(rag_hits)} faq={faq_hit is not None}")

        context_products: list[dict[str, Any]] = [h.product for h in rag_hits]
        spoken_clauses: list[str] = []
        first_audio_event = asyncio.Event()

        is_product_query = any(kw in task.combined_text.lower() for kw in ("kuji", "produk", "hadiah", "harga", "figur", "stok", "etalase", "beli", "spil", "one piece", "naruto", "dragon ball", "saint seiya", "yu gi oh", "yugioh", "ada apa", "ada gak", "yang lain"))
        rag_context = self.retriever.format_context_block(rag_hits) if is_product_query else ""
        faq_hint = str(faq_hit.faq["answer"]) if faq_hit is not None else ""
        messages = self.prompt_builder.build_messages(task, self.memory, rag_context, faq_hint, mode=self.mode, plan_text=self._plan_text_for_prompt())

        clause_queue = asyncio.Queue()
        first_token_event = asyncio.Event()
        consumer = asyncio.create_task(
            self._consume_tts_clauses(clause_queue, span, context_products, spoken_clauses, first_audio_event)
        )
        watcher = asyncio.create_task(self._soft_bridge_watcher(span, first_token_event))
        chunker = AdaptiveTextChunker()

        try:
            async with self._playback_lock:
                for _ in range(config.LLM_MAX_TOOL_ROUNDS):
                    chunker.reset()
                    tag_stream = ExpressionTagStream(allow_param=config.LLM_RAW_PARAM_ENABLED)
                    round_text_parts: list[str] = []
                    ordered_round: list = []
                    pending_data_calls: list[ToolCallRequest] = []
                    round_all_calls: list[ToolCallRequest] = []
                    session_chat_cues: list[SessionChatCue] = []

                    try:
                        async for ev in self.llm.stream_chat(messages, config.TOOLS_SCHEMA):
                            if ev.kind == "token":
                                if span.ttft_ms is None:
                                    span.mark_ttft()
                                first_token_event.set()
                                round_text_parts.append(ev.text)
                                ordered_round.append(("text", ev.text))
                                self.motion_director.hold_idle()
                                self.motion_director.feed_text("".join(round_text_parts))
                                if not config.TTS_WHOLE_RESPONSE_MODE:
                                    for item in tag_stream.feed(ev.text):
                                        if isinstance(item, SessionChatCue):
                                            session_chat_cues.append(item)
                                        elif isinstance(item, str):
                                            if not session_chat_cues:
                                                for ready_clause in chunker.feed(item):
                                                    await clause_queue.put(ready_clause)
                                        else:
                                            if not session_chat_cues:
                                                await clause_queue.put(item)
                            elif ev.kind == "expression":
                                ordered_round.append(("exp", ev.text or ""))
                                self.motion_director.hold_idle()
                                if ev.text and not config.TTS_WHOLE_RESPONSE_MODE:
                                    cue = ExprCue(ev.text)
                                    if not session_chat_cues:
                                        await clause_queue.put(cue)
                            elif ev.kind == "tool_call":
                                if span.ttft_ms is None:
                                    span.mark_ttft()
                                first_token_event.set()
                                for tc in ev.tool_calls:
                                    round_all_calls.append(tc)
                                    if self.tool_router.is_visual_async(tc.name):
                                        self.tool_router.dispatch_visual_fire_and_forget(tc)
                                    else:
                                        pending_data_calls.append(tc)
                    except Exception as llm_exc:
                        _log.error("[FALLBACK] %s backend error (%r); skipping hardcoded text fallback", config.LLM_PROVIDER, llm_exc)
                        first_token_event.set()
                        break

                    raw_round = "".join(round_text_parts)
                    if config.TTS_WHOLE_RESPONSE_MODE:
                        parsed_items = _items_from_ordered(ordered_round)
                        session_chat_cues.extend(
                            item for item in parsed_items if isinstance(item, SessionChatCue)
                        )
                        if not pending_data_calls and not session_chat_cues:
                            first_text_done = False
                            for item in parsed_items:
                                if isinstance(item, str):
                                    text_clean = " ".join(item.split())
                                    if not text_clean:
                                        continue
                                    if not first_text_done:
                                        first_text_done = True
                                        first_part, rest_part = _split_first_sentence(text_clean)
                                        await clause_queue.put(first_part)
                                        if rest_part:
                                            await clause_queue.put(rest_part)
                                    else:
                                        await clause_queue.put(text_clean)
                                elif isinstance(item, (ExprCue, ParamCue)):
                                    if not session_chat_cues:
                                        await clause_queue.put(item)
                                elif not isinstance(item, SessionChatCue):
                                    await clause_queue.put(item)
                    else:
                        for _item in tag_stream.flush():
                            if isinstance(_item, SessionChatCue):
                                session_chat_cues.append(_item)
                            elif isinstance(_item, str):
                                if not session_chat_cues:
                                    for _r in chunker.feed(_item):
                                        await clause_queue.put(_r)
                            else:
                                if not session_chat_cues:
                                    await clause_queue.put(_item)
                        tail = chunker.flush()
                        if tail and not pending_data_calls and not session_chat_cues:
                            await clause_queue.put(tail)

                    if session_chat_cues and not pending_data_calls:
                        seen_queries: list[str] = []
                        history_blocks: list[str] = []
                        for sc in session_chat_cues:
                            q_key = sc.query.strip() or "tail 10"
                            if q_key in seen_queries:
                                continue
                            seen_queries.append(q_key)
                            _log.info("[SESSION_CHAT] Reading session history query=%r", q_key)
                            history_text = self.session_logger.read_session_chat(
                                q_key, fallback_memory=self.memory
                            )
                            history_blocks.append(f"[Session Chat History ({q_key})]\n{history_text}")

                        speakers = ", ".join(task.usernames)
                        messages.append({"role": "assistant", "content": raw_round})
                        messages.append(
                            {
                                "role": "user",
                                "content": (
                                    "\n\n".join(history_blocks)
                                    + f"\n\n[Viewer Message ({speakers})]\n{task.combined_text}\n\n"
                                    "Gunakan riwayat percakapan sesi di atas untuk menjawab pertanyaan penonton secara langsung, "
                                    "natural, tanpa mengulang tag [SESSION_CHAT:...], dan akhiri dengan [END_OF_REPLY] di baris terakhir."
                                ),
                            }
                        )
                        continue

                    if not pending_data_calls:
                        break

                    if config.AUDIO_BRIDGE_ENABLED and any(c.name == "web_search" for c in pending_data_calls):
                        bridge_pcm = self.phrase_cache.get_bridge_hum_pcm()
                        if bridge_pcm and not first_audio_event.is_set():
                            first_audio_event.set()
                            self.analytics.audio_bridge_hits += 1
                            if span.ttfa_ms is None:
                                span.mark_ttfa()
                            await self.audio_router.enqueue_pcm(bridge_pcm, wait_finished=False)

                    tool_results = await self.tool_router.execute_batch(pending_data_calls)
                    for res in tool_results:
                        if isinstance(res.output.get("product"), dict):
                            self._merge_product(context_products, res.output["product"])
                        if isinstance(res.output.get("products"), list):
                            for prod in res.output["products"]:
                                if isinstance(prod, dict):
                                    self._merge_product(context_products, prod)

                    # Feed tool results back to LFM3 so it produces a grounded spoken answer
                    messages.append(
                        {
                            "role": "assistant",
                            "content": "".join(round_text_parts),
                            "tool_calls": [
                                {"function": {"name": tc.name, "arguments": tc.arguments}}
                                for tc in round_all_calls
                            ],
                        }
                    )
                    for res in tool_results:
                        messages.append(
                            {
                                "role": "tool",
                                "name": res.name,
                                "content": json.dumps(res.output, ensure_ascii=False),
                            }
                        )
        finally:
            watcher.cancel()
            try:
                await watcher
            except asyncio.CancelledError:
                pass
            await clause_queue.put(None)
            await consumer


        return self._finalize_turn(task, span, context_products, spoken_clauses)

    @staticmethod
    def _merge_product(target: list[dict[str, Any]], candidate: dict[str, Any]) -> None:
        cid = candidate.get("id")
        if cid and not any(item.get("id") == cid for item in target):
            target.append(candidate)

    def _finalize_turn(
        self,
        task: QueuedTask,
        span: LatencySpan,
        context_products: list[dict[str, Any]],
        spoken_clauses: list[str],
    ) -> dict[str, Any]:
        full_reply = " ".join(spoken_clauses).strip()
        product_names = [str(p.get("name", "")) for p in context_products]
        product_ids = [str(p.get("id", "")) for p in context_products if p.get("id")]

        self.queue.mark_done(task.task_id, status='answered')
        self.memory.record_turn(task.combined_text, full_reply, product_names)
        self.state.touch_chat_activity()
        telemetry = self.latency_tracker.commit_span(span)
        self.analytics.record_turn_completed(
            priority=task.priority,
            usernames=task.usernames,
            user_text=task.combined_text,
            assistant_text=full_reply,
            matched_product_ids=product_ids,
            ttfa_ms=telemetry.get("ttfa_ms"),
        )
        self.session_logger.log_conversation_turn(
            task_id=task.task_id,
            priority=task.priority,
            usernames=task.usernames,
            user_text=task.combined_text,
            lulu_reply=full_reply,
            product_ids=product_ids,
            telemetry=telemetry,
        )
        durs = telemetry.get("durations_ms", {})
        _log.info(
            "[TURN DONE %s] RAG=%.1fms | TTFT=%sms | TTS1=%.1fms | TTFA=%sms | Total=%sms | Alert=%s",
            task.task_id,
            durs.get("hybrid_rag_ms", 0.0),
            telemetry.get("ttft_ms"),
            durs.get("tts_first_chunk_ms", 0.0),
            telemetry.get("ttfa_ms"),
            telemetry.get("total_turn_ms"),
            telemetry.get("alert_level"),
        )
        return {
            "task_id": task.task_id,
            "reply": full_reply,
            "product_ids": product_ids,
            "telemetry": telemetry,
        }


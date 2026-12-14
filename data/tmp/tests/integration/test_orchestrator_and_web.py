"""Integration tests for ViLuluOrchestrator streaming pipeline and FastAPI endpoints."""

from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Any

import pytest
from fastapi.testclient import TestClient

from core.audio import TTSEngineBase
from core.engine import ChatEvent, ToolCallRequest
from core.engine.orchestrator import ViLuluOrchestrator
from core.llm import OllamaStreamEvent
from frontend.web.server import create_web_app


class FakeOllamaClient:
    """Deterministic streaming Ollama stub returning tokens + native tool calls."""

    def __init__(self) -> None:
        self.calls: int = 0

    async def aclose(self) -> None:
        return None

    async def check_health(self) -> tuple[bool, float, list[str]]:
        return True, 12.0, ["lfm3-vl:latest"]

    async def prewarm(self) -> float:
        return 10.0

    async def stream_chat(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
    ) -> AsyncIterator[OllamaStreamEvent]:
        self.calls += 1
        # Simulate parallel visual tool call + streamed multi-clause Indonesian reply
        yield OllamaStreamEvent(
            kind="tool_call",
            tool_calls=[
                ToolCallRequest(
                    call_id="tc_pin",
                    name="pin_product_banner",
                    arguments={"product_id": "PRD-001", "duration_seconds": 15},
                ),
                ToolCallRequest(
                    call_id="tc_expr",
                    name="trigger_expression",
                    arguments={"emotion": "happy"},
                ),
            ],
        )
        for token in [
            "Wah",
            " Kak",
            " Budi,",
            " Serum",
            " Vitamin",
            " C",
            " masih",
            " ready",
            " stok",
            " 24!",
            " Harganya",
            " promo",
            " Rp89.000",
            " aja",
            " nih.",
        ]:
            yield OllamaStreamEvent(kind="token", text=token)
        yield OllamaStreamEvent(kind="done", done=True)


class FakeTTSEngine(TTSEngineBase):
    """Deterministic zero-network PCM generator for integration testing."""

    name = "fake_tts"

    async def synthesize_pcm(self, text: str) -> bytes:
        return b"\x00\x01" * max(16, len(text))


@pytest.mark.asyncio
async def test_orchestrator_end_to_end_streaming_and_visual_tools() -> None:
    orch = ViLuluOrchestrator(
        persist_logs=False,
        enable_bridges=False,
        enable_external_ws=False,
        ollama_client=FakeOllamaClient(),  # type: ignore[arg-type]
        tts_engine=FakeTTSEngine(),
    )
    await orch.start()
    orch.retriever.refresh_from_products(
        [
            {
                "id": "PRD-001",
                "sku": "TEST-001",
                "etalase_no": 1,
                "name": "Lumina Glow Serum Vitamin C 20%",
                "brand": "Test",
                "category": "Skincare",
                "variants": ["30ml"],
                "normal_price": 149000,
                "promo_price": 89000,
                "discount_percent": 40,
                "stock": 24,
                "promo_tag": "PROMO",
                "pitch_highlight": "Test",
                "specs": {},
                "image_url": "/assets/overlay_media/default_product.svg",
            }
        ]
    )
    try:
        res = await orch.ingest_event(
            ChatEvent(
                event_id="evt_1",
                platform="tiktok",
                user_id="u_budi",
                username="Kak Budi",
                text="Etalase 1 serum vit c berapa harganya kak?",
                event_type="chat",
            )
        )
        assert res["accepted"] is True
        task, _ = orch.queue.pop_ready()
        assert task is not None

        out = await orch.process_task(task)
        assert "Rp89.000" in out["reply"]
        assert out["telemetry"]["ttft_ms"] is not None
        assert out["telemetry"]["ttfa_ms"] is not None
    finally:
        await orch.stop()


def test_web_server_dashboard_overlay_and_controls() -> None:
    orch = ViLuluOrchestrator(
        persist_logs=False,
        enable_bridges=False,
        enable_external_ws=False,
        ollama_client=FakeOllamaClient(),  # type: ignore[arg-type]
        tts_engine=FakeTTSEngine(),
    )
    app = create_web_app(orch, manage_lifecycle=True)
    with TestClient(app) as client:
        assert client.get("/dashboard").status_code == 200

        health = client.get("/api/health").json()
        assert health["running"] is True

        mute_res = client.post("/api/control/mute", json={"muted": True}).json()
        assert mute_res["is_muted"] is True

        whisper_res = client.post("/api/control/whisper", json={"instruction": "Fokus flash sale!"}).json()
        assert "Fokus flash sale!" in whisper_res["pending_whispers"]

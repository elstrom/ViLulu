"""Unit tests for TTS text sanitizer, per-session JSON logger, and TikTok non-chat events."""

from __future__ import annotations

import json
import pytest

from core.scripts import config
from core.audio.text_sanitizer import sanitize_for_tts
from core.stream_bridge.tiktok_client import TikTokChatBridge
from core.telemetry.session_logger import SessionFileLogger


def test_tts_text_sanitizer_normalizes_rupiah_units_and_abbreviations() -> None:
    raw = "Halo Kak! **Serum** 30ml SPF 50+ promo Rp89.000 (diskon 40%), bisa COD & BPOM! 🔥 https://spam.test"
    cleaned = sanitize_for_tts(raw)
    assert "89 ribu rupiah" in cleaned
    assert "30 mililiter" in cleaned
    assert "40 persen" in cleaned
    assert "C O D" in cleaned
    assert "B P O M" in cleaned
    assert "S P F" in cleaned
    assert "**" not in cleaned
    assert "https://" not in cleaned


def test_session_file_logger_writes_conversation_and_decisions(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(config, "SESSIONS_LOG_DIR", tmp_path)
    slogger = SessionFileLogger(enabled=True)
    slogger.log_decision("ANSWERED", "queued", "tiktok", "Kak Budi", "Etalase 1 berapa?", priority=1)
    slogger.log_decision("IGNORED", "profanity", "tiktok", "Troll", "dasar goblok")
    slogger.log_conversation_turn(
        task_id="task-000001",
        priority=1,
        usernames=["Kak Budi"],
        user_text="Etalase 1 berapa?",
        lulu_reply="Promo Rp89.000 Kak!",
        product_ids=["PRD-001"],
        telemetry={"ttfa_ms": 1100.0},
    )
    conv_data = json.loads(slogger.conversation_json_path.read_text(encoding="utf-8"))
    assert conv_data["total_turns"] == 1
    assert conv_data["turns"][0]["lulu_reply"] == "Promo Rp89.000 Kak!"
    assert len(slogger.decisions_jsonl_path.read_text(encoding="utf-8").splitlines()) == 2


@pytest.mark.asyncio
async def test_tiktok_bridge_handles_gift_follow_share_and_like_burst(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(config, "SESSIONS_LOG_DIR", tmp_path)
    slogger = SessionFileLogger(enabled=True)
    emitted = []

    async def _collect(evt) -> None:
        emitted.append(evt)

    bridge = TikTokChatBridge(_collect, session_logger=slogger)
    g = await bridge.handle_tiktok_event("gift", "u1", "Mega", gift_name="Rose", gift_count=3)
    f = await bridge.handle_tiktok_event("follow", "u2", "Rani")
    s = await bridge.handle_tiktok_event("share", "u3", "Andi")
    l1 = await bridge.handle_tiktok_event("like", "u4", "Budi", like_count=5)
    l2 = await bridge.handle_tiktok_event("like", "u4", "Budi", like_count=12)

    assert g["forwarded"] is True and "Rose" in g["text"]
    assert f["forwarded"] is True
    assert s["forwarded"] is True
    assert l1["forwarded"] is False
    assert l2["forwarded"] is True
    assert len(emitted) == 4
    assert len(slogger.tiktok_events_jsonl_path.read_text(encoding="utf-8").splitlines()) == 5

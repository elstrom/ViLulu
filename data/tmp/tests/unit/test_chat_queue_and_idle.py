"""Unit tests for 3-tier Priority Queue, deduplication, cooldown, TTL, and Idle Manager."""

from __future__ import annotations

import time

from core.scripts import config
from core.engine import ChatEvent, ChatPriorityQueue, IdleAutoPitchManager, StateManager


def test_priority_queue_orders_p1_buy_intent_before_p2_engagement() -> None:
    q = ChatPriorityQueue()
    p2 = ChatEvent("e1", "tiktok", "u1", "Rani", "Halo Lulu baru gabung!", "follow")
    p1 = ChatEvent("e2", "tiktok", "u2", "Budi", "Etalase 1 stok masih ready dan harga berapa?", "chat")

    s2, _, _ = q.enqueue(p2)
    s1, _, _ = q.enqueue(p1)
    assert s2 == "enqueued"
    assert s1 == "enqueued"

    first, _ = q.pop_ready()
    second, _ = q.pop_ready()
    assert first is not None and first.priority == config.PRIORITY_BUY_INTENT
    assert "Budi" in first.usernames
    assert second is not None and second.priority == config.PRIORITY_ENGAGEMENT


def test_priority_queue_deduplicates_similar_questions_and_enforces_cooldown() -> None:
    q = ChatPriorityQueue()
    e1 = ChatEvent("e1", "tiktok", "u1", "Budi", "Etalase 5 cardigan warna krem ready kak?", "chat")
    e2 = ChatEvent("e2", "tiktok", "u2", "Sinta", "Etalase 5 cardigan warna krem ready?", "chat")
    e_spam_same_user = ChatEvent("e3", "tiktok", "u1", "Budi", "Halo lagi kak", "chat")

    s1, _, _ = q.enqueue(e1)
    s2, task2, _ = q.enqueue(e2)
    s3, _, _ = q.enqueue(e_spam_same_user)

    assert s1 == "enqueued"
    assert s2 == "deduplicated"
    assert task2 is not None and task2.merged_count == 2
    assert set(task2.usernames) == {"Budi", "Sinta"}
    assert s3 == "cooldown_dropped"


def test_priority_queue_expires_stale_messages_after_ttl() -> None:
    q = ChatPriorityQueue()
    evt = ChatEvent("e1", "mock", "u1", "Andi", "Harga serum berapa?", "chat")
    _, task, _ = q.enqueue(evt)
    assert task is not None
    task.expires_at = time.monotonic() - 1.0
    popped, expired = q.pop_ready()
    assert popped is None
    assert expired >= 1


def test_idle_manager_triggers_deterministic_round_robin_after_idle_timeout() -> None:
    state = StateManager()
    q = ChatPriorityQueue()
    idle = IdleAutoPitchManager(state, q)
    products = [
        {
            "id": "PRD-001",
            "etalase_no": 1,
            "name": "Serum Vit C",
            "category": "Skincare",
            "normal_price": 149000,
            "promo_price": 89000,
            "stock": 10,
            "pitch_highlight": "Mencerahkan kulit kusam",
        },
        {
            "id": "PRD-002",
            "etalase_no": 2,
            "name": "Sunscreen SPF 50",
            "category": "Skincare",
            "normal_price": 115000,
            "promo_price": 69000,
            "stock": 8,
            "pitch_highlight": "Ringan bebas whitecast",
        },
    ]

    # Not idle yet
    assert idle.maybe_enqueue_pitch(products) is False

    # Force idle elapsed > IDLE_TRIGGER_SECONDS
    state.last_chat_activity_monotonic = time.monotonic() - (config.IDLE_TRIGGER_SECONDS + 2.0)
    assert idle.maybe_enqueue_pitch(products) is True
    task, _ = q.pop_ready()
    assert task is not None and task.priority == config.PRIORITY_IDLE_PITCH
    assert "PRD-001" in task.combined_text

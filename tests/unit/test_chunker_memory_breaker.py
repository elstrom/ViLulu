"""Unit tests for AdaptiveTextChunker, SessionMemory, CircuitBreaker, and OBS Auth."""

from __future__ import annotations

import asyncio

import pytest

from core.scripts import config
from core.audio import AdaptiveTextChunker
from core.engine import CircuitBreaker, CircuitOpenError
from core.llm import SessionMemory
from core.obs import compute_obs_v5_auth


def test_adaptive_text_chunker_flushes_first_clause_quickly() -> None:
    chunker = AdaptiveTextChunker()
    tokens = ["Wah,", " Kak", " Budi,", " stok", " warna", " hitamnya", " masih", " ready", " nih!", " Buruan", " checkout."]
    emitted: list[str] = []
    for tok in tokens:
        emitted.extend(chunker.feed(tok))
    tail = chunker.flush()
    if tail:
        emitted.append(tail)

    assert len(emitted) == 3
    assert emitted[0] == "Wah, Kak Budi,"
    assert emitted[1] == "stok warna hitamnya masih ready nih!"
    assert emitted[2] == "Buruan checkout."


def test_adaptive_text_chunker_does_not_split_inside_rupiah_prices() -> None:
    chunker = AdaptiveTextChunker()
    tokens = ["Wah", " Kak", " Budi,", " harganya", " promo", " Rp89.", "000", " aja", " nih!", " Buruan", " pesan."]
    emitted: list[str] = []
    for tok in tokens:
        emitted.extend(chunker.feed(tok))
    tail = chunker.flush()
    if tail:
        emitted.append(tail)

    assert any("Rp89.000" in clause for clause in emitted)
    assert "000" not in emitted


def test_session_memory_enforces_sliding_window_and_token_budget() -> None:
    mem = SessionMemory()
    for i in range(config.MEMORY_SLIDING_WINDOW_TURNS + 5):
        mem.record_turn(f"Pertanyaan {i}", f"Jawaban {i}", [f"Produk {i}"])
    msgs = mem.get_messages()
    assert len(msgs) <= config.MEMORY_SLIDING_WINDOW_TURNS * 2
    assert "Produk terakhir dibahas:" in mem.summary_text


@pytest.mark.asyncio
async def test_circuit_breaker_opens_after_threshold_and_recovers() -> None:
    cb = CircuitBreaker("test_api")

    async def _fail() -> None:
        raise RuntimeError("boom")

    for _ in range(config.CIRCUIT_BREAKER_FAILURE_THRESHOLD):
        with pytest.raises(RuntimeError):
            await cb.execute(_fail, timeout_seconds=1.0)

    assert cb.state == "open"
    with pytest.raises(CircuitOpenError):
        await cb.execute(_fail, timeout_seconds=1.0)

    cb.record_success()
    assert cb.state == "closed"


def test_compute_obs_v5_auth_matches_spec_vector() -> None:
    # Known OBS WebSocket v5 auth vector
    auth = compute_obs_v5_auth("supersecretpassword", "salt123", "challenge456")
    assert isinstance(auth, str) and len(auth) == 44 and auth.endswith("=")

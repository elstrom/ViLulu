"""Idle & Auto-Pitching Engine keeping the live broadcast engaging during quiet chat."""

from __future__ import annotations

import time
from typing import Any

from core.scripts import config
from core.engine.chat_queue import ChatPriorityQueue
from core.engine.state_manager import StateManager
from core.telemetry.logger import get_logger

_log = get_logger("core.idle_manager")


def format_rupiah(amount: int) -> str:
    """Format integer Rupiah price with Indonesian thousands dot separator."""
    return f"Rp{amount:,}".replace(",", ".")


class IdleAutoPitchManager:
    """Triggers deterministic product spotlight pitches when chat is silent > 15s."""

    def __init__(self, state: StateManager, queue: ChatPriorityQueue) -> None:
        self._state = state
        self._queue = queue
        self._product_cursor: int = 0
        self._template_cursor: int = 0
        self._last_pitch_at: float = 0.0

    def maybe_enqueue_pitch(self, products: list[dict[str, Any]], recent_topic: str = "") -> bool:
        """Check idle duration (counted after TTS/audio finishes) and enqueue a P3 pitch task if eligible."""
        if not config.IDLE_AUTO_PITCH_ENABLED:
            return False
        if not products or self._state.is_paused or self._state.is_speaking or self._state.audio_output_busy():
            return False
        if len(self._queue) > 0:
            return False

        now = time.monotonic()
        idle_elapsed = now - self._state.idle_reference_monotonic()
        since_last_pitch = now - self._last_pitch_at
        if idle_elapsed < config.IDLE_TRIGGER_SECONDS:
            return False
        if self._last_pitch_at > 0.0 and since_last_pitch < config.IDLE_PITCH_COOLDOWN_SECONDS:
            return False

        product = products[self._product_cursor % len(products)]
        template = config.IDLE_PITCH_TEMPLATES[self._template_cursor % len(config.IDLE_PITCH_TEMPLATES)]
        self._product_cursor += 1
        self._template_cursor += 1
        self._last_pitch_at = now

        pitch_text = template.format(
            product_name=product["name"],
            etalase_no=product["etalase_no"],
            category=product["category"],
            normal_price_fmt=format_rupiah(int(product["normal_price"])),
            promo_price_fmt=format_rupiah(int(product["promo_price"])),
            stock=product["stock"],
            pitch_highlight=product["pitch_highlight"],
        )
        topic_note = (
            f" Tetap nyambung atau lanjutkan obrolan dari topik sebelumnya ({recent_topic}) kalau masih relevan, sebelum transisi halus ke topik baru." 
            if recent_topic.strip()
            else ""
        )
        instruction = (
            f"Chat lagi sepi. Ngomong santai ke penonton secara luwes, ekspresif, dan boleh kasih opini pribadimu tentang topik ini: {pitch_text}.{topic_note} "
            "Dilarang pakai emoji. Jadilah host yang asyik diajak nongkrong."
        )
        self._queue.enqueue_system_task(
            priority=config.PRIORITY_IDLE_PITCH,
            text=instruction,
            source="idle_pitch",
        )
        _log.info("Queued deterministic idle pitch for %s (%s)", product["id"], product["name"])
        return True

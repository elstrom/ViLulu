"""Deterministic mock chat & burst load generator for testing and benchmarking."""

from __future__ import annotations

import asyncio

from core.scripts import config
from core.engine.events import ChatEvent
from core.stream_bridge.base import ChatEventCallback, StreamBridgeBase
from core.telemetry.logger import get_logger

_log = get_logger("stream_bridge.mock")


class MockChatBridge(StreamBridgeBase):
    """Deterministic chat stream bridge supporting burst stress testing (20-100+ msg/min)."""

    platform_name = "mock"

    def __init__(self, on_event: ChatEventCallback) -> None:
        super().__init__(on_event)
        self._cursor: int = 0
        self._seq: int = 0

    async def _run_session(self) -> None:
        _log.info("MockChatBridge ready (manual/API/burst trigger mode)")
        while self._running:
            await asyncio.sleep(1.0)

    def next_sample_event(self) -> ChatEvent:
        """Build the next deterministic ChatEvent from configured sample fixtures."""
        sample = config.MOCK_STRESS_SAMPLE_MESSAGES[
            self._cursor % len(config.MOCK_STRESS_SAMPLE_MESSAGES)
        ]
        self._cursor += 1
        self._seq += 1
        return ChatEvent(
            event_id=f"mock_{self._seq:06d}",
            platform="mock",
            user_id=f"{sample['user_id']}_{self._seq}",
            username=sample["username"],
            text=sample["text"],
            event_type=sample["event_type"],
        )

    async def emit_single(self, username: str, text: str, event_type: str = "chat", user_id: str = "") -> ChatEvent:
        """Inject a single interactive test chat message into the pipeline."""
        self._seq += 1
        uid = user_id or f"op_{username.lower().replace(' ', '_')}_{self._seq}"
        evt = ChatEvent(
            event_id=f"manual_{self._seq:06d}",
            platform="mock",
            user_id=uid,
            username=username,
            text=text,
            event_type=event_type,
        )
        await self._emit(evt)
        return evt

    async def emit_burst(self, total_messages: int, rate_per_minute: int) -> int:
        """Emit deterministic burst traffic at the specified messages-per-minute cadence."""
        interval = 60.0 / max(1, rate_per_minute)
        for idx in range(total_messages):
            evt = self.next_sample_event()
            await self._emit(evt)
            if idx + 1 < total_messages:
                await asyncio.sleep(interval)
        return total_messages

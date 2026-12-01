"""Base stream chat bridge with exponential backoff reconnect and unified event emission."""

from __future__ import annotations

import asyncio
from abc import ABC, abstractmethod
from collections.abc import Awaitable, Callable

from core.scripts import config
from core.engine.events import ChatEvent
from core.telemetry.logger import get_logger

_log = get_logger("stream_bridge.base")
ChatEventCallback = Callable[[ChatEvent], Awaitable[None]]


class StreamBridgeBase(ABC):
    """Abstract pure-text chat connector normalized across live streaming platforms."""

    platform_name: str

    def __init__(self, on_event: ChatEventCallback) -> None:
        self._on_event = on_event
        self._running: bool = False
        self._task: asyncio.Task[None] | None = None

    @abstractmethod
    async def _run_session(self) -> None:
        """Connect to the platform stream chat and forward ChatEvent objects via _emit."""

    async def _emit(self, event: ChatEvent) -> None:
        await self._on_event(event)

    async def _supervisor_loop(self) -> None:
        delay = config.BRIDGE_RECONNECT_INITIAL_SECONDS
        while self._running:
            try:
                await self._run_session()
                if not self._running:
                    break
                delay = config.BRIDGE_RECONNECT_INITIAL_SECONDS
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                _log.warning("%s bridge error (%s); reconnecting in %.1fs", self.platform_name, exc, delay)
                await asyncio.sleep(delay)
                delay = min(config.BRIDGE_RECONNECT_MAX_SECONDS, delay * config.BRIDGE_RECONNECT_MULTIPLIER)

    def start(self) -> None:
        if not self._running:
            self._running = True
            self._task = asyncio.create_task(self._supervisor_loop(), name=f"bridge_{self.platform_name}")

    async def stop(self) -> None:
        self._running = False
        if self._task is not None:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None

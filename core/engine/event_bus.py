"""Lightweight asynchronous publish-subscribe event bus."""

from __future__ import annotations

import asyncio
from collections import defaultdict
from collections.abc import Awaitable, Callable
from typing import Any

from core.telemetry.logger import get_logger

_log = get_logger("core.event_bus")
Subscriber = Callable[[dict[str, Any]], Awaitable[None]]


class EventBus:
    """Dispatches internal state updates to dashboard, overlay, and telemetry listeners."""

    def __init__(self) -> None:
        self._subscribers: dict[str, list[Subscriber]] = defaultdict(list)

    def subscribe(self, topic: str, handler: Subscriber) -> None:
        """Register an async callback for a topic name."""
        self._subscribers[topic].append(handler)

    async def publish(self, topic: str, payload: dict[str, Any]) -> None:
        """Invoke all subscribers for a topic concurrently without letting one crash others."""
        handlers = list(self._subscribers.get(topic, ()))
        if not handlers:
            return
        results = await asyncio.gather(*(h(payload) for h in handlers), return_exceptions=True)
        for res in results:
            if isinstance(res, Exception):
                _log.error("EventBus subscriber error on topic '%s': %s", topic, res)

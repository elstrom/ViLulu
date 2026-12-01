"""Circuit breaker and strict timeout wrapper for external integrations."""

from __future__ import annotations

import asyncio
import time
from collections.abc import Awaitable, Callable
from typing import TypeVar

from core.scripts import config
from core.telemetry.logger import get_logger

_log = get_logger("core.circuit_breaker")
T = TypeVar("T")


class CircuitOpenError(RuntimeError):
    """Raised when a circuit breaker is currently open and blocking calls."""


class CircuitBreaker:
    """Protects the real-time pipeline from stalling on slow or failed external APIs."""

    def __init__(self, name: str) -> None:
        self.name = name
        self._failure_count: int = 0
        self._state: str = "closed"
        self._opened_at: float = 0.0

    @property
    def state(self) -> str:
        """Return current circuit state, transitioning open -> half_open after cooldown."""
        if self._state == "open":
            elapsed = time.monotonic() - self._opened_at
            if elapsed >= config.CIRCUIT_BREAKER_RECOVERY_SECONDS:
                self._state = "half_open"
        return self._state

    def record_success(self) -> None:
        """Reset failure tracking after a successful call."""
        self._failure_count = 0
        self._state = "closed"

    def record_failure(self, reason: str) -> None:
        """Increment failure count and trip circuit open at configured threshold."""
        self._failure_count += 1
        _log.warning("Circuit '%s' failure #%d: %s", self.name, self._failure_count, reason)
        if self._failure_count >= config.CIRCUIT_BREAKER_FAILURE_THRESHOLD:
            self._state = "open"
            self._opened_at = time.monotonic()
            _log.error("Circuit '%s' OPEN for %.1fs", self.name, config.CIRCUIT_BREAKER_RECOVERY_SECONDS)

    async def execute(self, coro_fn: Callable[[], Awaitable[T]], timeout_seconds: float) -> T:
        """Run an async callable under a hard timeout and circuit state guard."""
        current = self.state
        if current == "open":
            raise CircuitOpenError(f"Circuit '{self.name}' is open")
        try:
            result = await asyncio.wait_for(coro_fn(), timeout=timeout_seconds)
        except asyncio.TimeoutError as exc:
            self.record_failure(f"timeout after {timeout_seconds}s")
            raise TimeoutError(f"External call '{self.name}' timed out after {timeout_seconds}s") from exc
        except Exception as exc:
            self.record_failure(repr(exc))
            raise
        self.record_success()
        return result

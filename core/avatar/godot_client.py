"""Alternative Godot Engine 4 (godot-live2d) WebSocket avatar client."""

from __future__ import annotations

import asyncio
import json
from typing import Any

import websockets
from websockets.exceptions import WebSocketException

from core.scripts import config
from core.engine.state_manager import StateManager
from core.telemetry.logger import get_logger

_log = get_logger("avatar.godot")


class GodotClient:
    """Persistent WebSocket JSON controller for custom Godot 4 Live2D studio."""

    def __init__(self, state: StateManager) -> None:
        self._state = state
        self._ws: Any = None
        self._running: bool = False
        self._task: asyncio.Task[None] | None = None

    async def _loop(self) -> None:
        delay = config.VTS_RECONNECT_INITIAL_SECONDS
        while self._running:
            try:
                self._state.set_health("vts", "connecting")
                async with websockets.connect(
                    config.GODOT_WS_URL,
                    open_timeout=config.VTS_CONNECT_TIMEOUT_SECONDS,
                ) as ws:
                    self._ws = ws
                    self._state.set_health("vts", "connected")
                    delay = config.VTS_RECONNECT_INITIAL_SECONDS
                    async for _ in ws:
                        if not self._running:
                            break
            except asyncio.CancelledError:
                raise
            except (OSError, TimeoutError, WebSocketException) as exc:
                self._ws = None
                self._state.set_health("vts", "disconnected")
                _log.debug("Godot Live2D unavailable (%s); retry in %.1fs", exc, delay)
                await asyncio.sleep(delay)
                delay = min(config.VTS_RECONNECT_MAX_SECONDS, delay * config.VTS_RECONNECT_MULTIPLIER)

    def start(self) -> None:
        if not self._running:
            self._running = True
            self._task = asyncio.create_task(self._loop(), name="godot_ws")

    async def stop(self) -> None:
        self._running = False
        if self._task is not None:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None
        self._state.set_health("vts", "disconnected")

    async def trigger_hotkey(self, hotkey_name: str) -> bool:
        """Send an expression/animation JSON event to Godot 4 studio."""
        if self._ws is None:
            return False
        try:
            await self._ws.send(json.dumps({"type": "trigger_hotkey", "name": hotkey_name}))
            return True
        except WebSocketException as exc:
            _log.warning("Godot trigger_hotkey(%s) failed: %s", hotkey_name, exc)
            return False

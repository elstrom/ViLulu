"""OBS Studio WebSocket v5 client implementing SHA256 auth and auto-reconnect."""

from __future__ import annotations

import asyncio
import base64
import hashlib
import json
from typing import Any

import websockets
from websockets.exceptions import WebSocketException

from core.scripts import config
from core.engine.state_manager import StateManager
from core.telemetry.logger import get_logger

_log = get_logger("obs.client")


def compute_obs_v5_auth(password: str, salt: str, challenge: str) -> str:
    """Compute OBS WebSocket v5 authentication response string."""
    secret_hash = hashlib.sha256(f"{password}{salt}".encode("utf-8")).digest()
    secret_b64 = base64.b64encode(secret_hash).decode("ascii")
    auth_hash = hashlib.sha256(f"{secret_b64}{challenge}".encode("utf-8")).digest()
    return base64.b64encode(auth_hash).decode("ascii")


class OBSClient:
    """Async OBS WebSocket v5 client with non-blocking scene switching."""

    def __init__(self, state: StateManager) -> None:
        self._state = state
        self._ws: Any = None
        self._identified: bool = False
        self._running: bool = False
        self._req_seq: int = 0
        self._task: asyncio.Task[None] | None = None
        self._lock = asyncio.Lock()

    def _next_req_id(self) -> str:
        self._req_seq += 1
        return f"obs_{self._req_seq}"

    async def _handshake(self, ws: Any) -> None:
        hello_raw = await asyncio.wait_for(ws.recv(), timeout=config.OBS_CONNECT_TIMEOUT_SECONDS)
        hello = json.loads(hello_raw)
        if hello.get("op") != 0:
            raise ConnectionError(f"Expected OBS Hello op=0, got {hello}")

        d = hello.get("d", {})
        identify_data: dict[str, Any] = {"rpcVersion": 1}
        auth = d.get("authentication")
        if auth:
            identify_data["authentication"] = compute_obs_v5_auth(
                config.OBS_WS_PASSWORD,
                str(auth["salt"]),
                str(auth["challenge"]),
            )
        await ws.send(json.dumps({"op": 1, "d": identify_data}))
        identified_raw = await asyncio.wait_for(ws.recv(), timeout=config.OBS_CONNECT_TIMEOUT_SECONDS)
        identified = json.loads(identified_raw)
        if identified.get("op") != 2:
            raise PermissionError(f"OBS WebSocket Identify rejected: {identified}")
        self._identified = True
        _log.info("Connected & identified with OBS WebSocket v5 at %s", config.OBS_WS_URL)

    async def _loop(self) -> None:
        delay = config.OBS_RECONNECT_INITIAL_SECONDS
        while self._running:
            try:
                self._state.set_health("obs", "connecting")
                async with websockets.connect(
                    config.OBS_WS_URL,
                    open_timeout=config.OBS_CONNECT_TIMEOUT_SECONDS,
                ) as ws:
                    self._ws = ws
                    await self._handshake(ws)
                    self._state.set_health("obs", "connected")
                    delay = config.OBS_RECONNECT_INITIAL_SECONDS
                    async for _ in ws:
                        if not self._running:
                            break
            except asyncio.CancelledError:
                raise
            except (OSError, TimeoutError, WebSocketException, ConnectionError, PermissionError, ValueError) as exc:
                self._ws = None
                self._identified = False
                self._state.set_health("obs", "disconnected")
                _log.debug("OBS WebSocket unavailable (%s); retry in %.1fs", exc, delay)
                await asyncio.sleep(delay)
                delay = min(config.OBS_RECONNECT_MAX_SECONDS, delay * config.OBS_RECONNECT_MULTIPLIER)

    def start(self) -> None:
        if not self._running:
            self._running = True
            self._task = asyncio.create_task(self._loop(), name="obs_ws")

    async def stop(self) -> None:
        self._running = False
        if self._task is not None:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None
        if self._ws is not None:
            try:
                await self._ws.close()
            except WebSocketException as exc:
                _log.debug("Error closing OBS socket: %s", exc)
            self._ws = None
        self._state.set_health("obs", "disconnected")

    async def set_scene(self, scene_name: str) -> bool:
        """Switch OBS program scene via OBS WebSocket v5 Request (op=6)."""
        if not self._identified or self._ws is None:
            return False
        payload = {
            "op": 6,
            "d": {
                "requestType": "SetCurrentProgramScene",
                "requestId": self._next_req_id(),
                "requestData": {"sceneName": scene_name},
            },
        }
        try:
            async with self._lock:
                await self._ws.send(json.dumps(payload))
            return True
        except WebSocketException as exc:
            _log.warning("OBS set_scene(%s) failed: %s", scene_name, exc)
            return False

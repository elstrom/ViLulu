"""WebSocket bridge for the browser Live2D viewer.

Pushes per-tick avatar parameters (mouth, head, body) and emote events from the
Python motion pipeline to `web/live2d_viewer.html` over ws://127.0.0.1:8765.
"""

from __future__ import annotations

import asyncio
import json
import math
from typing import Any

import numpy as np

try:  # websockets >= 13
    from websockets.asyncio.server import Server, serve as _ws_serve
except Exception:  # pragma: no cover - very old websockets
    from websockets.legacy.server import serve as _ws_serve  # type: ignore
    Server = Any  # type: ignore

from core.telemetry.logger import get_logger

_log = get_logger("agent.live2d_bridge")

CONNECTED_CLIENTS: set[Any] = set()

_server: Any | None = None
_server_task: asyncio.Task[None] | None = None


async def register(websocket: Any) -> None:
    CONNECTED_CLIENTS.add(websocket)
    _log.info("Live2D Web Client connected. Total clients: %d", len(CONNECTED_CLIENTS))
    try:
        async for _message in websocket:
            try:
                data = json.loads(_message)
            except json.JSONDecodeError as exc:
                _log.warning("[LIVE2D-BRIDGE] Failed to parse JSON message: %s", exc)
                continue
            if isinstance(data, dict) and data.get("type") in ("expression", "emote"):
                _log.info("[EXPR-RELAY] %s %s", data.get("type"), data.get("payload"))
                await broadcast_event(data["type"], data.get("payload") or {})
    except Exception as exc:
        _log.error("[LIVE2D-BRIDGE] Client socket error: %s", exc, exc_info=True)
    finally:
        CONNECTED_CLIENTS.discard(websocket)
        _log.info("Live2D Web Client disconnected.")


async def _send_with_timeout(client: Any, message: str, timeout: float = 0.05) -> None:
    try:
        await asyncio.wait_for(client.send(message), timeout=timeout)
    except asyncio.TimeoutError:
        _log.warning("[LIVE2D-BRIDGE] Send timeout to client (timeout=%.2fs)", timeout)
    except Exception as exc:
        _log.error("[LIVE2D-BRIDGE] Send error: %s", exc, exc_info=True)


async def broadcast_event(event_type: str, payload: dict) -> None:
    if not CONNECTED_CLIENTS:
        return
    message = json.dumps({"type": event_type, "payload": payload}, separators=(",", ":"))
    clients = list(CONNECTED_CLIENTS)
    results = await asyncio.gather(
        *(_send_with_timeout(client, message) for client in clients),
        return_exceptions=True,
    )
    for client, result in zip(clients, results):
        if isinstance(result, Exception):
            CONNECTED_CLIENTS.discard(client)


def calculate_rms_amplitude(audio_chunk_pcm16: bytes) -> float:
    """Normalized RMS amplitude (0..1) of a 16-bit PCM chunk (debug helper)."""
    if not audio_chunk_pcm16:
        return 0.0
    samples = np.frombuffer(audio_chunk_pcm16[: len(audio_chunk_pcm16) - len(audio_chunk_pcm16) % 2], dtype=np.int16).astype(np.float32)
    if len(samples) == 0:
        return 0.0
    rms = math.sqrt(float(np.mean(samples ** 2)))
    return float(np.round(min(1.0, rms / 12000.0), 3))


class WebBridgeSink:
    """ParamSink that broadcasts the motion director tick to browser viewers."""

    async def send_parameters(self, values: dict[str, float]) -> None:
        if not CONNECTED_CLIENTS:
            return
        await broadcast_event(
            "avatar_params",
            {name: round(float(value), 4) for name, value in values.items()},
        )

    async def send_event(self, event_type: str, payload: dict) -> None:
        await broadcast_event(event_type, payload)


async def start_bridge_server(host: str = "127.0.0.1", port: int = 8765) -> Any:
    """Start the viewer bridge and keep it running until the task is cancelled."""
    global _server
    _log.info("Starting Live2D WebSocket Bridge on ws://%s:%d", host, port)
    try:
        _server = await _ws_serve(register, host, port, ping_interval=20, ping_timeout=20, max_queue=64)
        _log.info("Live2D WebSocket Bridge ready")
    except Exception as exc:
        _log.error("[LIVE2D-BRIDGE] Failed to start server on %s:%d: %s", host, port, exc, exc_info=True)
        raise
    await asyncio.Future()


async def start_bridge_task(host: str = "127.0.0.1", port: int = 8765) -> asyncio.Task[None]:
    """Launch the bridge as a background task (safe to call twice)."""
    global _server_task
    if _server_task is not None and not _server_task.done():
        return _server_task
    _server_task = asyncio.create_task(start_bridge_server(host, port), name="live2d_bridge")
    _server_task.add_done_callback(lambda t: _log.error("[LIVE2D-BRIDGE] Bridge task ended unexpectedly: %s", t.exception()) if t.exception() else None)
    # Give the listener a moment so a connection right after startup does not race.
    for _ in range(20):
        await asyncio.sleep(0.05)
        if _server is not None:
            break
    return _server_task


async def stop_bridge_server() -> None:
    global _server, _server_task
    if _server is not None:
        _server.close()
        try:
            await _server.wait_closed()
        except Exception as exc:
            _log.error("[LIVE2D-BRIDGE] Bridge close error: %s", exc, exc_info=True)
        _server = None
    if _server_task is not None:
        _server_task.cancel()
        try:
            await _server_task
        except (asyncio.CancelledError, Exception) as exc:
            _log.error("[LIVE2D-BRIDGE] Bridge task cancellation error: %s", exc, exc_info=True)
    CONNECTED_CLIENTS.clear()

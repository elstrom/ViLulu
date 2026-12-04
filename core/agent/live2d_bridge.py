"""WebSocket Bridge server for streaming TTS audio amplitude & emote triggers to Live2D Web Viewer."""

from __future__ import annotations

import asyncio
import json
import math
import numpy as np
from typing import Set

import websockets
from websockets.server import WebSocketServerProtocol

from core.telemetry.logger import get_logger

_log = get_logger("agent.live2d_bridge")

CONNECTED_CLIENTS: Set[WebSocketServerProtocol] = set()

async def register(websocket: WebSocketServerProtocol):
    CONNECTED_CLIENTS.add(websocket)
    _log.info("Live2D Web Client connected. Total clients: %d", len(CONNECTED_CLIENTS))
    try:
        await websocket.wait_closed()
    finally:
        CONNECTED_CLIENTS.remove(websocket)
        _log.info("Live2D Web Client disconnected.")

async def broadcast_event(event_type: str, payload: dict):
    if not CONNECTED_CLIENTS:
        return
    message = json.dumps({"type": event_type, "payload": payload})
    await asyncio.gather(*[client.send(message) for client in CONNECTED_CLIENTS], return_exceptions=True)

def calculate_rms_amplitude(audio_chunk_pcm16: bytes) -> float:
    """Calculate normalized RMS amplitude (0.0 to 1.0) from 16-bit PCM audio chunk."""
    if not audio_chunk_pcm16:
        return 0.0
    samples = np.frombuffer(audio_chunk_pcm16, dtype=np.int16).astype(np.float32)
    if len(samples) == 0:
        return 0.0
    rms = math.sqrt(np.mean(samples ** 2))
    # Normalize assuming typical max RMS for speech ~10000-15000
    normalized = min(1.0, rms / 12000.0)
    return float(np.round(normalized, 3))

async def stream_audio_lip_sync(audio_pcm16: bytes, sample_rate: int = 24000, chunk_duration_ms: int = 40):
    """Simulate real-time streaming of audio amplitude frames for Live2D lip sync."""
    bytes_per_sample = 2  # int16
    chunk_size = int(sample_rate * (chunk_duration_ms / 1000.0) * bytes_per_sample)
    
    for i in range(0, len(audio_pcm16), chunk_size):
        chunk = audio_pcm16[i : i + chunk_size]
        amplitude = calculate_rms_amplitude(chunk)
        
        await broadcast_event("lip_sync", {
            "mouth_open": amplitude,
            "mouth_form": 0.0,  # neutral
        })
        await asyncio.sleep(chunk_duration_ms / 1000.0)
    
    # Send mouth close event at end of audio stream
    await broadcast_event("lip_sync", {"mouth_open": 0.0, "mouth_form": 0.0})

async def start_bridge_server(host: str = "127.0.0.1", port: int = 8765):
    _log.info("Starting Live2D WebSocket Bridge on ws://%s:%d", host, port)
    async with websockets.serve(register, host, port):
        await asyncio.Future()  # run forever

"""WebSocket hub pushing live product pin banners and dashboard telemetry to web UIs."""

from __future__ import annotations

import asyncio
import base64
from typing import Any

from fastapi import WebSocket

from core.telemetry.logger import get_logger

_log = get_logger("obs.overlay_server")


class OverlayBroadcastHub:
    """Manages active Browser Source overlay and Operator Dashboard WebSocket subscribers."""

    def __init__(self) -> None:
        self._overlay_clients: set[WebSocket] = set()
        self._dashboard_clients: set[WebSocket] = set()

    def register_overlay(self, ws: WebSocket) -> None:
        self._overlay_clients.add(ws)

    def unregister_overlay(self, ws: WebSocket) -> None:
        self._overlay_clients.discard(ws)

    def register_dashboard(self, ws: WebSocket) -> None:
        self._dashboard_clients.add(ws)
        self._audio_client = ws

    def unregister_dashboard(self, ws: WebSocket) -> None:
        self._dashboard_clients.discard(ws)

    async def _broadcast(self, clients: set[WebSocket], message: dict[str, Any]) -> None:
        if not clients:
            return
        stale: list[WebSocket] = []

        async def _send_one(client: WebSocket) -> None:
            try:
                await client.send_json(message)
            except Exception as exc:
                _log.debug("Removing stale WebSocket client: %s", exc)
                stale.append(client)

        await asyncio.gather(*(_send_one(c) for c in list(clients)))
        for ws in stale:
            clients.discard(ws)

    async def broadcast_banner(self, banner_state: dict[str, Any]) -> None:
        """Push pinned product banner update to all OBS Browser Source pages."""
        await self._broadcast(
            self._overlay_clients,
            {"type": "banner_update", "banner": banner_state},
        )

    async def broadcast_speech_subtitle(self, text: str, emotion: str) -> None:
        """Push live caption & avatar expression badge to OBS Browser Source overlay."""
        await self._broadcast(
            self._overlay_clients,
            {"type": "subtitle_update", "text": text, "emotion": emotion},
        )

    async def broadcast_dashboard_state(self, payload: dict[str, Any]) -> None:
        """Push real-time KPI, queue, and state telemetry to Operator Dashboards."""
        await self._broadcast(
            self._dashboard_clients,
            {"type": "dashboard_state", **payload},
        )

    async def broadcast_audio_pcm(self, pcm_bytes: bytes, sample_rate: int) -> None:
        """Push synthesized PCM audio chunk to connected Operator Dashboards."""
        import logging as _lgo; _lgo.getLogger('ViLulu.overlay').info('[PCM-BCAST] dashboard_clients=%d bytes=%d', len(self._dashboard_clients), len(pcm_bytes))
        if not self._dashboard_clients or not pcm_bytes:
            return
        await self._broadcast(
            self._dashboard_clients,
            {
                "type": "audio_pcm",
                "sample_rate": sample_rate,
                "pcm_b64": base64.b64encode(pcm_bytes).decode("ascii"),
            },
        )

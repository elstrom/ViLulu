"""Ambil screenshot sumber OBS lewat OBS WebSocket v5 (satu koneksi sekali pakai)."""

from __future__ import annotations

import asyncio
import json
from typing import Any

import websockets

from core.obs.obs_client import compute_obs_v5_auth
from core.scripts import config


async def save_source_screenshot(source_name: str, file_path: str, timeout: float = 15.0) -> None:
    """Minta OBS menyimpan screenshot source ke file_path dalam format jpg."""
    async with websockets.connect(
        config.OBS_WS_URL,
        open_timeout=config.OBS_CONNECT_TIMEOUT_SECONDS,
    ) as ws:
        hello = json.loads(await asyncio.wait_for(ws.recv(), timeout=timeout))
        if hello.get("op") != 0:
            raise ConnectionError(f"OBS Hello tidak valid: {hello}")
        identify: dict[str, Any] = {"rpcVersion": 1}
        auth = (hello.get("d") or {}).get("authentication")
        if auth:
            identify["authentication"] = compute_obs_v5_auth(
                config.OBS_WS_PASSWORD,
                str(auth["salt"]),
                str(auth["challenge"]),
            )
        await ws.send(json.dumps({"op": 1, "d": identify}))
        identified = json.loads(await asyncio.wait_for(ws.recv(), timeout=timeout))
        if identified.get("op") != 2:
            raise PermissionError(f"OBS menolak identify: {identified}")

        if source_name == "__PROGRAM__":
            scene_req = "vilulu_program_scene"
            await ws.send(json.dumps({"op": 6, "d": {"requestType": "GetCurrentProgramScene", "requestId": scene_req}}))
            while True:
                msg = json.loads(await asyncio.wait_for(ws.recv(), timeout=timeout))
                if msg.get("op") != 7 or (msg.get("d") or {}).get("requestId") != scene_req:
                    continue
                resp = (msg.get("d") or {}).get("responseData") or {}
                source_name = str(resp.get("currentProgramSceneName") or "")
                break
            if not source_name:
                raise RuntimeError("OBS tidak mengembalikan scene program aktif")
        request_id = "vilulu_snapshot"
        await ws.send(
            json.dumps(
                {
                    "op": 6,
                    "d": {
                        "requestType": "SaveSourceScreenshot",
                        "requestId": request_id,
                        "requestData": {
                            "sourceName": source_name,
                            "imageFormat": "jpg",
                            "imageFilePath": file_path,
                            "imageCompressionQuality": 90,
                        },
                    },
                }
            )
        )
        while True:
            msg = json.loads(await asyncio.wait_for(ws.recv(), timeout=timeout))
            if msg.get("op") != 7:
                continue
            d = msg.get("d") or {}
            if d.get("requestId") != request_id:
                continue
            status = d.get("requestStatus") or {}
            if not status.get("result"):
                raise RuntimeError(
                    f"SaveSourceScreenshot gagal: {status.get('code')} {status.get('comment', '')}"
                )
            return

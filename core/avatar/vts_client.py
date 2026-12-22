"""VTube Studio Public WebSocket API client: single reader task, requestID routing, parameter translation, and batched injection."""

from __future__ import annotations

import asyncio
import json
import math
import time
from typing import Any

import websockets
from websockets.exceptions import WebSocketException

from core.scripts import config
from core.engine.state_manager import StateManager
from core.telemetry.logger import get_logger

_log = get_logger("avatar.vts")

_RECOVERABLE = (ConnectionError, TimeoutError, WebSocketException, ValueError)
_DBG_KNOWN = frozenset(('ParamMouthOpenY', 'ParamMouthForm', 'ParamAngleX', 'ParamAngleY', 'ParamAngleZ', 'ParamEyeBallX', 'ParamEyeBallY', 'ParamBrowLY', 'ParamBrowRY', 'ParamBodyAngleX', 'ParamBodyAngleY', 'ParamBodyAngleZ', 'ParamEyeLSmile', 'ParamEyeRSmile', 'ParamCheek', 'ParamEyeLOpen', 'ParamEyeROpen', 'ParamBreath'))

# Custom VTS tracking input parameters created via ParameterCreationRequest
CUSTOM_VTS_PARAMETERS: tuple[dict[str, Any], ...] = (
    {
        "parameterName": "ViLuluBodyX",
        "explanation": "ViLulu procedural body X rotation (-10 to 10)",
        "min": -10.0,
        "max": 10.0,
        "defaultValue": 0.0,
    },
    {
        "parameterName": "ViLuluBodyY",
        "explanation": "ViLulu procedural body Y rotation (-10 to 10)",
        "min": -10.0,
        "max": 10.0,
        "defaultValue": 0.0,
    },
    {
        "parameterName": "ViLuluBodyZ",
        "explanation": "ViLulu procedural body Z tilt (-10 to 10)",
        "min": -10.0,
        "max": 10.0,
        "defaultValue": 0.0,
    },
    {
        "parameterName": "ViLuluEyeSmile",
        "explanation": "ViLulu procedural eye smile curve (0 to 1)",
        "min": 0.0,
        "max": 1.0,
        "defaultValue": 0.0,
    },
    {
        "parameterName": "ViLuluCheek",
        "explanation": "ViLulu procedural cheek blush intensity (0 to 1)",
        "min": 0.0,
        "max": 1.0,
        "defaultValue": 0.0,
    },
    {
        "parameterName": "ViLuluBreath",
        "explanation": "ViLulu procedural breathing cycle (0 to 1)",
        "min": 0.0,
        "max": 1.0,
        "defaultValue": 0.5,
    },
)


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def map_cubism_to_vts(values: dict[str, float]) -> dict[str, float]:
    """Translate Live2D Cubism Param* outputs from MotionDirector into VTube Studio tracking inputs."""
    mapped: dict[str, float] = {}
    for key, raw_val in values.items():
        val = float(raw_val)
        if not math.isfinite(val):
            continue
        if key == "ParamMouthOpenY":
            mapped["MouthOpen"] = _clamp(val, 0.0, 1.0)
        elif key == "ParamMouthForm":
            mapped["MouthSmile"] = _clamp((val + 1.0) * 0.5, 0.0, 1.0)
        elif key == "ParamAngleX":
            mapped["FaceAngleX"] = _clamp(val, -30.0, 30.0)
        elif key == "ParamAngleY":
            mapped["FaceAngleY"] = _clamp(val, -30.0, 30.0)
        elif key == "ParamAngleZ":
            mapped["FaceAngleZ"] = _clamp(val, -30.0, 30.0)
        elif key == "ParamEyeBallX":
            mapped["EyeLeftX"] = _clamp(val, -1.0, 1.0)
            mapped["EyeRightX"] = _clamp(val, -1.0, 1.0)
        elif key == "ParamEyeBallY":
            mapped["EyeLeftY"] = _clamp(val, -1.0, 1.0)
            mapped["EyeRightY"] = _clamp(val, -1.0, 1.0)
        elif key == "ParamBrowLY":
            mapped["Brows"] = _clamp((val + 1.0) * 0.5, 0.0, 1.0)
        elif key == "ParamBrowRY":
            if "Brows" not in mapped:
                mapped["Brows"] = _clamp((val + 1.0) * 0.5, 0.0, 1.0)
        elif key == "ParamBodyAngleX":
            mapped["ViLuluBodyX"] = _clamp(val, -10.0, 10.0)
        elif key == "ParamBodyAngleY":
            mapped["ViLuluBodyY"] = _clamp(val, -10.0, 10.0)
        elif key == "ParamBodyAngleZ":
            mapped["ViLuluBodyZ"] = _clamp(val, -10.0, 10.0)
        elif key == "ParamEyeLSmile":
            mapped["ViLuluEyeSmile"] = _clamp(val, 0.0, 1.0)
        elif key == "ParamEyeRSmile":
            if "ViLuluEyeSmile" not in mapped:
                mapped["ViLuluEyeSmile"] = _clamp(val, 0.0, 1.0)
        elif key == "ParamCheek":
            mapped["ViLuluCheek"] = _clamp(val, 0.0, 1.0)
        elif key == "ParamEyeLOpen":
            mapped["EyeOpenLeft"] = _clamp(val, 0.0, 1.0)
        elif key == "ParamEyeROpen":
            mapped["EyeOpenRight"] = _clamp(val, 0.0, 1.0)
        elif key == "ParamBreath":
            mapped["ViLuluBreath"] = _clamp(val, 0.0, 1.0)
        elif not key.startswith("Param"):
            mapped[key] = val
    return mapped


class VTSClient:
    """Persistent WebSocket client. One reader task routes each response to its waiting request."""

    def __init__(self, state: StateManager) -> None:
        self._state = state
        self._ws: Any = None
        self._running: bool = False
        self._authenticated: bool = False
        self._token: str = config.VTS_AUTH_TOKEN
        if not self._token and config.VTS_TOKEN_FILE_PATH.exists():
            self._token = config.VTS_TOKEN_FILE_PATH.read_text(encoding="utf-8").strip()
        self._hotkey_ids: dict[str, str] = {}
        self._registered_custom_params: set[str] = set()
        self._req_seq: int = 0
        self._runner_task: asyncio.Task[None] | None = None
        self._reader_task: asyncio.Task[None] | None = None
        self._pending: dict[str, asyncio.Future[dict[str, Any]]] = {}
        self._send_lock = asyncio.Lock()
        self._last_api_error_log_ts: float = 0.0
        self._dbg_last_ts: float = 0.0
        self._dbg_busy: bool = False

    def _next_id(self) -> str:
        self._req_seq += 1
        return f"vts_{self._req_seq}"

    def _envelope(self, message_type: str, data: dict[str, Any] | None = None) -> dict[str, Any]:
        return {
            "apiName": "VTubeStudioPublicAPI",
            "apiVersion": "1.0",
            "requestID": self._next_id(),
            "messageType": message_type,
            "data": data or {},
        }

    async def _send(self, payload: dict[str, Any]) -> None:
        if self._ws is None:
            raise ConnectionError("VTS WebSocket is not connected")
        async with self._send_lock:
            await self._ws.send(json.dumps(payload))

    async def _request(self, message_type: str, data: dict[str, Any] | None = None) -> dict[str, Any]:
        """Send one request and wait for the response that carries the same requestID."""
        payload = self._envelope(message_type, data)
        req_id = str(payload["requestID"])
        fut: asyncio.Future[dict[str, Any]] = asyncio.get_running_loop().create_future()
        self._pending[req_id] = fut
        try:
            await self._send(payload)
            return await asyncio.wait_for(fut, timeout=config.VTS_CONNECT_TIMEOUT_SECONDS)
        finally:
            self._pending.pop(req_id, None)

    async def _reader(self, ws: Any) -> None:
        """The only place that calls recv(). Routes matched replies and logs throttled unsolicited APIErrors."""
        while True:
            raw = await ws.recv()
            try:
                msg = json.loads(raw)
            except ValueError as exc:
                _log.warning("[VTS-READER] failed to parse JSON message: %s", exc)
                continue
            fut = self._pending.get(str(msg.get("requestID", "")))
            if fut is not None and not fut.done():
                fut.set_result(msg)
                continue
            if msg.get("messageType") == "APIError":
                now = time.monotonic()
                if now - self._last_api_error_log_ts >= 5.0:
                    self._last_api_error_log_ts = now
                    err_data = msg.get("data", {})
                    _log.error(
                        "VTS unsolicited APIError (id=%s, code=%s): %s",
                        err_data.get("errorID"),
                        err_data.get("errorCode"),
                        err_data.get("message"),
                    )

    def _teardown_socket(self) -> None:
        """Sync cleanup run whenever the socket is gone: stop the reader and fail requests still waiting."""
        if self._reader_task is not None:
            self._reader_task.cancel()
            self._reader_task = None
        for fut in list(self._pending.values()):
            if not fut.done():
                fut.set_exception(ConnectionError("VTS connection closed"))
        self._pending.clear()
        self._ws = None
        self._authenticated = False

    async def _register_custom_parameters(self) -> None:
        """Ensure all custom ViLulu tracking input parameters exist in VTube Studio."""
        existing_names: set[str] = set()
        try:
            list_resp = await self._request("InputParameterListRequest", {})
            for item in list_resp.get("data", {}).get("customParameters", []):
                name = str(item.get("name", "")).strip()
                if name:
                    existing_names.add(name)
            for item in list_resp.get("data", {}).get("defaultParameters", []):
                name = str(item.get("name", "")).strip()
                if name:
                    existing_names.add(name)
        except _RECOVERABLE as exc:
            _log.error("[VTS-PARAM] InputParameterListRequest failed: %s", exc, exc_info=True)

        created_count = 0
        for spec in CUSTOM_VTS_PARAMETERS:
            param_name = str(spec["parameterName"])
            if param_name in existing_names:
                self._registered_custom_params.add(param_name)
                continue
            try:
                resp = await self._request("ParameterCreationRequest", dict(spec))
                if resp.get("messageType") == "ParameterCreationResponse":
                    self._registered_custom_params.add(param_name)
                    created_count += 1
                elif resp.get("messageType") == "APIError":
                    err_data = resp.get("data", {})
                    _log.error(
                        "VTS ParameterCreationRequest(%s) error (id=%s, code=%s): %s",
                        param_name,
                        err_data.get("errorID"),
                        err_data.get("errorCode"),
                        err_data.get("message"),
                    )
            except _RECOVERABLE as exc:
                _log.error("[VTS-PARAM] ParameterCreationRequest(%s) failed: %s", param_name, exc, exc_info=True)

        _log.info(
            "VTS custom tracking inputs ready (%d/%d active, %d newly created)",
            len(self._registered_custom_params),
            len(CUSTOM_VTS_PARAMETERS),
            created_count,
        )

    async def _authenticate_and_sync_hotkeys(self) -> None:
        """Authenticate using configured token (or request one), register custom inputs, and cache hotkeys."""
        if not self._token:
            _log.info("[VTS-AUTH] No token cached, requesting new authentication token...")
            tok_resp = await self._request(
                "AuthenticationTokenRequest",
                {
                    "pluginName": config.VTS_PLUGIN_NAME,
                    "pluginDeveloper": config.VTS_PLUGIN_DEVELOPER,
                },
            )
            self._token = str(tok_resp.get("data", {}).get("authenticationToken", ""))
            if self._token:
                config.VTS_TOKEN_FILE_PATH.parent.mkdir(parents=True, exist_ok=True)
                config.VTS_TOKEN_FILE_PATH.write_text(self._token, encoding="utf-8")
                _log.info("Saved persistent VTube Studio auth token to %s", config.VTS_TOKEN_FILE_PATH)
            else:
                _log.error("[VTS-AUTH] AuthenticationTokenRequest returned empty token: %s", tok_resp)

        if not self._token:
            raise PermissionError("VTube Studio did not return an authenticationToken")

        _log.info("[VTS-AUTH] Attempting authentication with token...")
        auth_resp = await self._request(
            "AuthenticationRequest",
            {
                "pluginName": config.VTS_PLUGIN_NAME,
                "pluginDeveloper": config.VTS_PLUGIN_DEVELOPER,
                "authenticationToken": self._token,
            },
        )
        if not auth_resp.get("data", {}).get("authenticated", False):
            err_reason = auth_resp.get("data", {}).get("reason", "unknown")
            _log.error("[VTS-AUTH] Authentication failed: %s", auth_resp)
            # If token is invalid/revoked, delete it so a fresh one can be obtained
            if "invalid" in err_reason.lower() or "revoked" in err_reason.lower():
                _log.warning("[VTS-AUTH] Token appears invalid/revoked. Deleting token file for fresh auth.")
                try:
                    config.VTS_TOKEN_FILE_PATH.unlink(missing_ok=True)
                except Exception:
                    pass
                self._token = ""
            raise PermissionError(f"VTS auth failed: {auth_resp}")

        _log.info("[VTS-AUTH] Authentication successful")
        self._authenticated = True
        await self._register_custom_parameters()
        hk_resp = await self._request("HotkeysInCurrentModelRequest", {})
        self._hotkey_ids.clear()
        available_hotkeys = hk_resp.get("data", {}).get("availableHotkeys", [])
        for hk in available_hotkeys:
            name = str(hk.get("name", "")).strip()
            hid = str(hk.get("hotkeyID", "")).strip()
            if name and hid:
                self._hotkey_ids[name] = hid
        if not self._hotkey_ids:
            _log.warning("[VTS-AUTH] Hotkey cache is EMPTY — availableHotkeys list was empty or malformed: %s", available_hotkeys)
        _log.info("[EXPR-VTS] Authenticated VTube Studio (%d hotkeys cached): %s", len(self._hotkey_ids), list(self._hotkey_ids.keys()))

    async def _connection_loop(self) -> None:
        delay = config.VTS_RECONNECT_INITIAL_SECONDS
        while self._running:
            try:
                _log.info("[VTS-CONN] Connecting to %s...", config.VTS_WS_URL)
                self._state.set_health("vts", "connecting")
                async with websockets.connect(
                    config.VTS_WS_URL,
                    open_timeout=config.VTS_CONNECT_TIMEOUT_SECONDS,
                ) as ws:
                    self._ws = ws
                    _log.info("[VTS-CONN] WebSocket connected")
                    self._reader_task = asyncio.create_task(self._reader(ws), name="vts_reader")
                    await self._authenticate_and_sync_hotkeys()
                    self._state.set_health("vts", "connected")
                    delay = config.VTS_RECONNECT_INITIAL_SECONDS
                    while self._running:
                        await asyncio.sleep(2.0)
                        await self._request("APIStateRequest", {})
            except asyncio.CancelledError:
                raise
            except (OSError, TimeoutError, WebSocketException, PermissionError, ValueError, ConnectionError) as exc:
                self._teardown_socket()
                self._state.set_health("vts", "disconnected")
                _log.error("[VTS-CONN] Connection failed (%s): %s; retry in %.1fs", type(exc).__name__, exc, delay)
                await asyncio.sleep(delay)
                delay = min(config.VTS_RECONNECT_MAX_SECONDS, delay * config.VTS_RECONNECT_MULTIPLIER)
            finally:
                self._teardown_socket()

    def start(self) -> None:
        """Start background VTS WebSocket connection and auto-reconnect manager."""
        if not self._running:
            self._running = True
            self._runner_task = asyncio.create_task(self._connection_loop(), name="vts_ws")
            self._runner_task.add_done_callback(
                lambda t: _log.error("[VTS-CONN] Runner task ended unexpectedly: %s", t.exception(), exc_info=t.exception()) if t.exception() else None
            )
            _log.info("[VTS-CONN] Background connection task started")

    async def stop(self) -> None:
        """Disconnect cleanly and cancel reconnect loop."""
        self._running = False
        if self._runner_task is not None:
            self._runner_task.cancel()
            try:
                await self._runner_task
            except asyncio.CancelledError:
                pass
            self._runner_task = None
        if self._ws is not None:
            try:
                await self._ws.close()
            except WebSocketException as exc:
                _log.debug("Error closing VTS socket: %s", exc)
        self._teardown_socket()
        self._state.set_health("vts", "disconnected")

    async def trigger_hotkey(self, hotkey_name: str) -> bool:
        """Trigger a VTube Studio hotkey by mapped name or cached hotkeyID."""
        if not self._authenticated or self._ws is None:
            _log.warning("[EXPR-VTS] trigger_hotkey(%s) skipped: authenticated=%s ws=%s", hotkey_name, self._authenticated, self._ws is not None)
            return False
        hotkey_id = self._hotkey_ids.get(hotkey_name, hotkey_name)
        _log.info("[EXPR-VTS] trigger_hotkey: hotkey_name=%r hotkey_id=%r", hotkey_name, hotkey_id)
        try:
            resp = await self._request("HotkeyTriggerRequest", {"hotkeyID": hotkey_id})
            result = resp.get("messageType") == "HotkeyTriggerResponse"
            if not result:
                _log.error("[EXPR-VTS] HotkeyTriggerRequest failed: unexpected response messageType=%s, full_response=%s", resp.get("messageType"), resp)
            else:
                _log.info("[EXPR-VTS] HotkeyTriggerResponse: %s (hotkey=%r)", result, hotkey_name)
            return result
        except _RECOVERABLE as exc:
            _log.error("[EXPR-VTS] trigger_hotkey(%s) failed: %s", hotkey_name, exc, exc_info=True)
            return False

    async def inject_mouth_open(self, value: float) -> bool:
        """Legacy single-parameter injection. MotionDirector.send_parameters should be used instead."""
        return await self.send_parameters({"ParamMouthOpenY": _clamp(float(value), 0.0, 1.0)})

    async def _dbg_probe(self, data: dict[str, Any]) -> None:
        """Kirim satu permintaan berbalasan untuk memastikan VTS menerima semua sumbu."""
        self._dbg_busy = True
        try:
            resp = await self._request("InjectParameterDataRequest", data)
            if resp.get("messageType") == "APIError":
                err_data = resp.get("data", {})
                _log.error(
                    "[VTS-PROBE] Probe REJECTED: errorID=%s, errorCode=%s, message=%s",
                    err_data.get("errorID"),
                    err_data.get("errorCode"),
                    err_data.get("message"),
                )
            else:
                _log.debug("[VTS-PROBE] Probe OK: VTS menerima %d sumbu", len(data.get("parameterValues", [])))
        except _RECOVERABLE as exc:
            _log.error("[VTS-PROBE] Probe failed: %s", exc, exc_info=True)
        finally:
            self._dbg_busy = False

    async def send_parameters(self, values: dict[str, float]) -> bool:
        """Fire-and-forget batched injection translating Cubism Param* outputs to VTS tracking inputs."""
        if not self._authenticated or self._ws is None:
            _log.debug("[VTS-SEND] Skipped: authenticated=%s ws=%s", self._authenticated, self._ws is not None)
            return False
        vts_values = map_cubism_to_vts(values)
        if not vts_values:
            _log.debug("[VTS-SEND] No mappable parameters after translation")
            return False
        payload = self._envelope(
            "InjectParameterDataRequest",
            {
                "faceFound": True,
                "mode": "set",
                "parameterValues": [{"id": name, "value": val} for name, val in vts_values.items()],
            },
        )
        now = time.monotonic()
        if now - self._dbg_last_ts >= 2.0:
            self._dbg_last_ts = now
            dropped = [k for k in values if k.startswith("Param") and k not in _DBG_KNOWN]
            if dropped:
                _log.warning("[VTS] parameter tidak dikenali, dibuang: %s", dropped)
            _log.debug("[VTS] kirim %d sumbu (dari %d input): %s", len(vts_values), len(values), sorted(vts_values)[:8])
            if not self._dbg_busy:
                asyncio.get_running_loop().create_task(self._dbg_probe(dict(payload["data"])))
        try:
            await self._send(payload)
            return True
        except _RECOVERABLE as exc:
            _log.error("[VTS-SEND] Parameter injection failed: %s", exc, exc_info=True)
            return False


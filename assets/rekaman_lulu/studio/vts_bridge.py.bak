
import asyncio
import json
import uuid
from pathlib import Path
from typing import Any
import websockets

from .interpolator import DEFAULT_PARAMS

HERE = Path("D:/MyProjects/ViLulu/assets/rekaman_lulu/studio/vts_bridge.py").resolve().parent
BASE = HERE.parent
TOKEN_FILE = BASE / "runner" / "vts_token.txt"
VTS_URL = "ws://127.0.0.1:8001"
PLUGIN = {"pluginName": "Rekam Lulu", "pluginDeveloper": "ViLulu"}

CUSTOM_PARAMS = [
    ("ViLuluBodyX", -10.0, 10.0, 0.0),
    ("ViLuluBodyY", -10.0, 10.0, 0.0),
    ("ViLuluBodyZ", -10.0, 10.0, 0.0),
    ("ViLuluEyeSmile", 0.0, 1.0, 0.0),
    ("ViLuluCheek", 0.0, 1.0, 0.0),
    ("ViLuluBreath", 0.0, 1.0, 0.5),
]


class VTSBridge:
    def __init__(self, url: str = VTS_URL) -> None:
        self.url = url
        self.ws: Any = None
        self.connected: bool = False
        self.model_name: str = ""
        self.last_error: str = ""
        self.current_params: dict[str, float] = dict(DEFAULT_PARAMS)
        self.streaming_enabled: bool = True
        self._lock = asyncio.Lock()
        self._task: asyncio.Task | None = None
        self._stop = False

    async def start(self) -> None:
        if self._task is None:
            self._stop = False
            self._task = asyncio.create_task(self._loop())

    async def stop(self) -> None:
        self._stop = True
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None
        if self.ws:
            try:
                await self.ws.close()
            except Exception:
                pass
            self.ws = None
        self.connected = False

    async def _req(self, msg_type: str, data: dict[str, Any]) -> dict[str, Any]:
        if self.ws is None:
            raise RuntimeError("WebSocket VTS belum terhubung")
        rid = uuid.uuid4().hex[:8]
        payload = {
            "apiName": "VTubeStudioPublicAPI",
            "apiVersion": "1.0",
            "requestID": rid,
            "messageType": msg_type,
            "data": data,
        }
        await self.ws.send(json.dumps(payload))
        while True:
            raw = await asyncio.wait_for(self.ws.recv(), timeout=10.0)
            msg = json.loads(raw)
            if msg.get("requestID") == rid:
                if msg.get("messageType") == "APIError":
                    raise RuntimeError(str(msg.get("data", {}).get("message", "VTS APIError")))
                return msg.get("data", {})

    async def _connect_and_auth(self) -> None:
        self.ws = await websockets.connect(self.url, ping_interval=20, ping_timeout=20)
        token = TOKEN_FILE.read_text(encoding="utf-8").strip() if TOKEN_FILE.exists() else ""
        if not token:
            res = await self._req("AuthenticationTokenRequest", PLUGIN)
            token = res["authenticationToken"]
            TOKEN_FILE.parent.mkdir(parents=True, exist_ok=True)
            TOKEN_FILE.write_text(token, encoding="utf-8")

        auth = await self._req("AuthenticationRequest", dict(PLUGIN, authenticationToken=token))
        if not auth.get("authenticated"):
            res = await self._req("AuthenticationTokenRequest", PLUGIN)
            token = res["authenticationToken"]
            TOKEN_FILE.write_text(token, encoding="utf-8")
            auth = await self._req("AuthenticationRequest", dict(PLUGIN, authenticationToken=token))
            if not auth.get("authenticated"):
                raise RuntimeError("VTube Studio menolak autentikasi plugin Rekam Lulu.")

        for name, lo, hi, default_val in CUSTOM_PARAMS:
            try:
                await self._req("ParameterCreationRequest", {
                    "parameterName": name,
                    "explanation": "ViLulu Studio Control",
                    "min": lo,
                    "max": hi,
                    "defaultValue": default_val,
                })
            except Exception:
                pass

        try:
            mdata = await self._req("CurrentModelRequest", {})
            self.model_name = mdata.get("modelName", "lulu")
        except Exception:
            self.model_name = "unknown"

        self.connected = True
        self.last_error = ""

    def set_params(self, params: dict[str, float]) -> None:
        for k, v in params.items():
            self.current_params[k] = float(v)
        if "EyeLeftX" in params:
            self.current_params["EyeRightX"] = float(params["EyeLeftX"])
        if "EyeLeftY" in params:
            self.current_params["EyeRightY"] = float(params["EyeLeftY"])

    async def push_once(self, override_params: dict[str, float] | None = None) -> None:
        if override_params:
            self.set_params(override_params)
        if not self.connected or self.ws is None:
            return
        values = [{"id": k, "value": float(v)} for k, v in self.current_params.items()]
        async with self._lock:
            await self._req("InjectParameterDataRequest", {"parameterValues": values})

    async def _loop(self) -> None:
        while not self._stop:
            try:
                if not self.connected or self.ws is None:
                    await self._connect_and_auth()
                if self.streaming_enabled:
                    await self.push_once()
                await asyncio.sleep(1.0 / 35.0)
            except asyncio.CancelledError:
                break
            except Exception as exc:
                self.connected = False
                self.last_error = str(exc)
                if self.ws:
                    try:
                        await self.ws.close()
                    except Exception:
                        pass
                    self.ws = None
                await asyncio.sleep(2.0)
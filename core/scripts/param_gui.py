import asyncio
import json
import threading
import time
import tkinter as tk

import websockets

from core.scripts import config

SLIDERS = [
    ("FaceAngleX", -30, 30, 0),
    ("FaceAngleY", -30, 30, 0),
    ("FaceAngleZ", -30, 30, 0),
    ("EyeOpenLeft", 0, 1, 1),
    ("EyeOpenRight", 0, 1, 1),
    ("EyeRightX", -1, 1, 0),
    ("EyeRightY", -1, 1, 0),
    ("MouthOpen", 0, 1, 0),
    ("MouthSmile", 0, 1, 0),
    ("Brows", 0, 1, 0.5),
    ("ViLuluBodyX", -10, 10, 0),
    ("ViLuluBodyY", -10, 10, 0),
    ("ViLuluBodyZ", -10, 10, 0),
    ("ViLuluEyeSmile", 0, 1, 0),
    ("ViLuluCheek", 0, 1, 0),
    ("ViLuluBreath", 0, 1, 0.5),
]
DEFAULTS = {name: default for name, _, _, default in SLIDERS}


def make_msg(values):
    return json.dumps({
        "apiName": "VTubeStudioPublicAPI",
        "apiVersion": "1.0",
        "requestID": "gui" + str(time.time()),
        "messageType": "InjectParameterDataRequest",
        "data": {"faceFound": True, "mode": "set", "parameterValues": [{"id": k, "value": float(v)} for k, v in values.items()]},
    })


class VTSWorker:
    def __init__(self):
        self.loop = asyncio.new_event_loop()
        threading.Thread(target=self.loop.run_forever, daemon=True).start()
        self.ws = None
        self.state = dict(DEFAULTS)

    def call(self, coro):
        return asyncio.run_coroutine_threadsafe(coro, self.loop)

    def set(self, name, value):
        self.state[name] = float(value)

    async def _connect(self):
        self.ws = await websockets.connect(config.VTS_WS_URL)
        tok = config.VTS_TOKEN_FILE_PATH.read_text(encoding="utf-8").strip()
        plugin = {"pluginName": config.VTS_PLUGIN_NAME, "pluginDeveloper": config.VTS_PLUGIN_DEVELOPER, "authenticationToken": tok}
        await self.ws.send(json.dumps({"apiName": "VTubeStudioPublicAPI", "apiVersion": "1.0", "requestID": "auth", "messageType": "AuthenticationRequest", "data": plugin}))
        resp = json.loads(await self.ws.recv())
        if not resp.get("data", {}).get("authenticated"):
            await self.ws.close()
            self.ws = None
            return False
        self.loop.create_task(self._pump())
        return True

    async def _pump(self):
        last = None
        while self.ws is not None:
            await asyncio.sleep(1 / 30)
            if self.state == last:
                continue
            last = dict(self.state)
            try:
                await self.ws.send(make_msg(last))
                await self.ws.recv()
            except Exception:
                self.ws = None

    async def _close(self):
        if self.ws is not None:
            await self.ws.close()
            self.ws = None


def main():
    worker = VTSWorker()
    try:
        ok = worker.call(worker._connect()).result(timeout=15)
    except Exception as exc:
        print("gagal konek:", exc)
        return
    if not ok:
        print("auth gagal")
        return

    root = tk.Tk()
    root.title("ViLulu param tester")
    tk.Label(root, text="terhubung ke VTS", fg="green").pack(anchor="w", padx=8, pady=4)
    scales = {}
    for name, lo, hi, _ in SLIDERS:
        row = tk.Frame(root)
        row.pack(fill="x", padx=8, pady=2)
        tk.Label(row, text=name, width=16, anchor="w").pack(side="left")
        scale = tk.Scale(row, from_=lo, to=hi, resolution=0.01, orient="horizontal", length=380,
                         command=lambda v, n=name: worker.set(n, v))
        scale.set(DEFAULTS[name])
        scale.pack(side="left")
        entry = tk.Entry(row, width=8)
        entry.pack(side="left", padx=4)

        def apply(s=scale, e=entry):
            try:
                s.set(float(e.get()))
            except ValueError:
                pass

        tk.Button(row, text="set", command=apply).pack(side="left")
        scales[name] = scale

    def reset():
        for n, s in scales.items():
            s.set(DEFAULTS[n])

    tk.Button(root, text="reset semua", command=reset).pack(pady=6)
    def dump():
        vals = {n: round(float(s.get()), 2) for n, s in scales.items()}
        print(json.dumps(vals))
    tk.Button(root, text="print nilai", command=dump).pack(pady=6)

    def on_close():
        try:
            worker.call(worker._close()).result(timeout=5)
        except Exception:
            pass
        root.destroy()

    root.protocol("WM_DELETE_WINDOW", on_close)
    root.mainloop()


if __name__ == "__main__":
    main()


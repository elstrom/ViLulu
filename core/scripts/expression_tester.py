import asyncio
import json
import time
from datetime import datetime
from pathlib import Path

import websockets

from core.scripts import config

ROOT = Path(__file__).resolve().parents[2]
RATINGS_PATH = ROOT / "data" / "expression_ratings.json"

FPS = 30
TRANSITION_S = 0.6

NEUTRAL = {"FaceAngleX": 0.0, "FaceAngleY": 0.0, "FaceAngleZ": 0.0, "EyeOpenLeft": 1.0, "EyeOpenRight": 1.0, "EyeRightX": 0.0, "EyeRightY": 0.0, "MouthOpen": 0.0, "MouthSmile": 0.0, "Brows": 0.5}

PRESETS = {
    "happy": {"FaceAngleY": 5, "MouthSmile": 1.0, "MouthOpen": 0.0, "EyeOpenLeft": 0.8, "EyeOpenRight": 0.8, "Brows": 0.7},
    "excited": {"FaceAngleY": -5, "FaceAngleZ": 5, "MouthSmile": 1.0, "MouthOpen": 0.6, "EyeOpenLeft": 1.0, "EyeOpenRight": 1.0, "Brows": 0.9},
    "surprised": {"FaceAngleY": -8, "MouthOpen": 0.8, "EyeOpenLeft": 1.0, "EyeOpenRight": 1.0, "Brows": 1.0},
    "thinking": {"FaceAngleX": -10, "FaceAngleZ": 12, "EyeRightX": 0.5, "EyeRightY": 0.3, "EyeOpenLeft": 0.6, "EyeOpenRight": 0.6, "Brows": 0.4},
    "explaining": {"FaceAngleX": 6, "FaceAngleY": -3, "MouthOpen": 0.3, "MouthSmile": 0.4, "EyeOpenLeft": 0.9, "EyeOpenRight": 0.9, "Brows": 0.6},
    "sad": {"FaceAngleY": -15, "FaceAngleZ": -8, "EyeOpenLeft": 0.4, "EyeOpenRight": 0.4, "Brows": 0.3},
    "angry": {"FaceAngleY": 8, "EyeOpenLeft": 0.7, "EyeOpenRight": 0.7, "Brows": 0.15, "MouthOpen": 0.0, "MouthSmile": 0.0},
}


def make_msg(values):
    return json.dumps({
        "apiName": "VTubeStudioPublicAPI",
        "apiVersion": "1.0",
        "requestID": "inj" + str(time.time()),
        "messageType": "InjectParameterDataRequest",
        "data": {"faceFound": True, "mode": "set", "parameterValues": [{"id": k, "value": float(v)} for k, v in values.items()]},
    })


async def inject(ws, values):
    await ws.send(make_msg(values))
    await ws.recv()


async def transition(ws, start, end):
    steps = max(1, int(TRANSITION_S * FPS))
    for i in range(1, steps + 1):
        t = i / steps
        e = t * t * (3 - 2 * t)
        await inject(ws, {k: start[k] + (end[k] - start[k]) * e for k in end})
        await asyncio.sleep(1 / FPS)


async def connect():
    ws = await websockets.connect(config.VTS_WS_URL)
    token = config.VTS_TOKEN_FILE_PATH.read_text(encoding="utf-8").strip()
    plugin = {"pluginName": config.VTS_PLUGIN_NAME, "pluginDeveloper": config.VTS_PLUGIN_DEVELOPER, "authenticationToken": token}
    await ws.send(json.dumps({"apiName": "VTubeStudioPublicAPI", "apiVersion": "1.0", "requestID": "auth", "messageType": "AuthenticationRequest", "data": plugin}))
    resp = json.loads(await ws.recv())
    if not resp.get("data", {}).get("authenticated"):
        raise SystemExit("auth gagal")
    return ws


async def ask(prompt):
    return (await asyncio.to_thread(input, prompt)).strip()


def save(entry):
    RATINGS_PATH.parent.mkdir(parents=True, exist_ok=True)
    data = json.loads(RATINGS_PATH.read_text(encoding="utf-8")) if RATINGS_PATH.exists() else []
    data.append(entry)
    RATINGS_PATH.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


async def main():
    ws = await connect()
    names = list(PRESETS)
    cur = dict(NEUTRAL)
    try:
        while True:
            print()
            for i, name in enumerate(names, 1):
                print(f"  {i}. {name}")
            choice = await ask("pilih 1-7, q untuk keluar: ")
            if choice.lower() == "q":
                break
            if not (choice.isdigit() and 1 <= int(choice) <= len(names)):
                continue
            name = names[int(choice) - 1]
            target = {**NEUTRAL, **PRESETS[name]}
            await transition(ws, cur, target)
            cur = target
            print(f"[{name}] tampil, lihat modelnya lalu beri nilai")
            score = await ask("nilai 1-5 (enter lewati): ")
            note = await ask("catatan (enter lewati): ")
            await transition(ws, cur, NEUTRAL)
            cur = dict(NEUTRAL)
            save({"time": datetime.now().isoformat(timespec="seconds"), "expression": name, "score": score, "note": note})
    finally:
        await inject(ws, NEUTRAL)
        await ws.close()

    if RATINGS_PATH.exists():
        rows = json.loads(RATINGS_PATH.read_text(encoding="utf-8"))
        grouped = {}
        for r in rows:
            if str(r["score"]).isdigit():
                grouped.setdefault(r["expression"], []).append(int(r["score"]))
        print()
        for name, scores in grouped.items():
            print(f"{name}: rata-rata {sum(scores) / len(scores):.1f} dari {len(scores)} penilaian")


if __name__ == "__main__":
    asyncio.run(main())

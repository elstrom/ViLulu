import asyncio
import json
import math
import random
import time

import websockets

from core.scripts import config

FPS = 30

NEUTRAL = {"head_x": 0.0, "head_y": 0.0, "head_z": 0.0, "body_x": 0.0, "body_y": 0.0, "body_z": 0.0, "eyes": 1.0, "gaze_x": 0.0, "gaze_y": 0.0, "mouth": 0.0, "smile": 0.0, "eyesmile": 0.0, "cheek": 0.0, "brows": 0.5, "wink": 0.0, "wink_l": 0.0}


def clamp(v, lo, hi):
    return max(lo, min(hi, v))


def excited_frames():
    frames = []
    for i in range(6):
        up = i % 2 == 0
        frames.append((0.35, {"body_y": 9.0 if up else -2.0, "head_y": 12.0 if up else -3.0, "mouth": 0.8 if up else 0.3, "body_x": random.uniform(-3, 3), "eyes": 1.0, "brows": 1.0, "smile": 0.6, "eyesmile": 0.3, "cheek": 1.0, "gaze_y": 0.4 if up else 0.0}))
    frames.append((1.0, {"body_y": 4.0, "head_y": 5.0, "mouth": 0.4, "body_x": 0.0, "head_x": 0.0}))
    return frames


def explaining_frames():
    return [
        (0.6, {"mouth": 0.5, "head_x": 5.0, "body_x": 3.0, "gaze_x": 0.3, "brows": 0.6}),
        (0.5, {"mouth": 0.1}),
        (0.5, {"mouth": 0.5}),
        (0.6, {"mouth": 0.2, "head_x": -4.0, "body_x": -3.0, "gaze_x": -0.2}),
        (0.5, {"mouth": 0.5}),
        (0.5, {"mouth": 0.1}),
        (0.8, {"mouth": 0.0, "head_x": 0.0, "body_x": 0.0, "gaze_x": 0.0, "brows": 0.5}),
    ]

PRESETS = {
    "happy": [
        (0.6, {"smile": 0.6, "eyesmile": 0.3, "cheek": 0.9, "brows": 0.8, "body_y": 6.0, "head_y": 8.0, "gaze_y": 0.3}),
        (0.9, {"body_y": 4.0, "head_y": 4.0, "body_z": 5.0, "head_z": 6.0, "gaze_x": 0.5}),
        (0.8, {"body_z": -5.0, "head_z": -6.0, "gaze_x": -0.5}),
        (0.8, {"body_z": 5.0, "head_z": 6.0, "gaze_x": 0.5}),
        (0.8, {"body_y": 8.0, "head_y": 10.0, "body_z": 0.0, "head_z": 0.0, "gaze_x": 0.0, "gaze_y": 0.4, "eyesmile": 0.2}),
    ],
    "excited": excited_frames(),
    "surprised": [
        (0.25, {"mouth": 1.0, "brows": 1.0, "eyes": 1.0, "body_y": 8.0, "head_y": 20.0, "gaze_y": 0.5}),
        (1.0, {"mouth": 0.8, "body_y": 6.0, "head_y": 15.0, "head_z": 6.0}),
        (0.6, {"mouth": 0.6, "head_z": -6.0, "body_z": -4.0}),
        (0.6, {"mouth": 0.9, "head_z": 6.0, "body_z": 4.0}),
        (1.0, {"mouth": 0.2, "brows": 0.4, "eyes": 0.8, "body_y": 0.0, "head_y": 0.0, "head_z": 0.0, "body_z": 0.0, "gaze_y": 0.0}),
    ],
    "thinking": [
        (0.9, {"head_z": 18.0, "body_z": 8.0, "body_x": -5.0, "head_x": -12.0, "gaze_x": 0.8, "gaze_y": 0.6, "brows": 0.4, "mouth": 0.0}),
        (1.2, {"gaze_x": 0.9, "gaze_y": 0.2, "head_x": -16.0, "body_x": -8.0}),
        (1.0, {"gaze_x": -0.5, "gaze_y": 0.3, "head_z": 12.0, "body_z": 5.0}),
        (1.2, {"gaze_x": 0.2, "gaze_y": 0.7, "head_z": 20.0, "body_z": 9.0, "head_x": -10.0}),
        (1.0, {"gaze_x": 0.6, "gaze_y": 0.5, "head_z": 14.0, "body_z": 6.0, "brows": 0.6}),
    ],
    "explaining": explaining_frames(),
    "sad": [
        (1.2, {"head_y": -25.0, "body_y": -10.0, "brows": 0.1, "smile": 0.0, "mouth": 0.0, "eyes": 0.0}),
        (0.5, {"head_x": -14.0, "body_x": -5.0}),
        (0.5, {"head_x": 14.0, "body_x": 5.0}),
        (0.5, {"head_x": -14.0, "body_x": -5.0}),
        (0.5, {"head_x": 14.0, "body_x": 5.0}),
        (1.0, {"head_x": 0.0, "body_x": 0.0, "head_y": -18.0, "body_y": -7.0}),
        (1.0, {"eyes": 0.0, "head_y": -22.0, "body_y": -9.0}),
    ],
    "cute": [
        (1.0, {"body_z": 8.0, "head_z": 15.0, "body_y": 3.0, "head_y": 6.0, "smile": 0.6, "eyesmile": 0.5, "cheek": 1.0, "brows": 0.8, "mouth": 0.1, "gaze_x": 0.0, "gaze_y": 0.0}),
        (0.8, {"body_z": -8.0, "head_z": -15.0}),
        (0.8, {"body_z": 8.0, "head_z": 15.0}),
        (0.8, {"body_z": -8.0, "head_z": -15.0}),
        (1.0, {"body_z": 6.0, "head_z": 12.0, "mouth": 0.4}),
        (1.2, {"mouth": 0.0, "body_y": 6.0}),
    ],
    "agree": [
        (0.5, {"brows": 0.6, "smile": 0.4, "eyesmile": 0.3, "body_y": 4.0, "head_y": 6.0}),
        (0.4, {"body_y": -8.0, "head_y": -20.0}),
        (0.4, {"body_y": 4.0, "head_y": 8.0}),
        (0.4, {"body_y": -8.0, "head_y": -20.0}),
        (0.4, {"body_y": 4.0, "head_y": 8.0}),
        (0.4, {"body_y": -8.0, "head_y": -20.0}),
        (0.6, {"body_y": 2.0, "head_y": 4.0, "smile": 0.5, "eyesmile": 0.4}),
    ],
    "disagree": [
        (0.5, {"body_x": -10.0, "head_x": -25.0, "brows": 0.2, "smile": 0.0, "gaze_x": 0.3}),
        (0.5, {"body_x": 10.0, "head_x": 25.0, "gaze_x": -0.3}),
        (0.5, {"body_x": -10.0, "head_x": -25.0, "gaze_x": 0.3}),
        (0.5, {"body_x": 10.0, "head_x": 25.0, "gaze_x": -0.3}),
        (0.5, {"body_x": -10.0, "head_x": -25.0, "gaze_x": 0.3}),
        (0.6, {"body_x": 0.0, "head_x": 0.0, "brows": 0.3, "mouth": 0.2, "gaze_x": 0.0}),
    ],
    "narsis": [
        (1.0, {"body_x": -8.56, "body_y": 3.05, "body_z": 4.66, "head_x": 5.86, "head_y": -12.41, "head_z": 30.0, "wink": 1.0, "wink_l": 0.0, "eyes": 1.0, "smile": 1.0, "eyesmile": 1.0, "cheek": 0.49, "brows": 1.0, "mouth": 0.14, "gaze_x": 0.2, "gaze_y": 0.39}),
        (2.0, {}),
        (0.8, {"wink": 0.0, "wink_l": 0.0, "body_x": 0.0, "body_z": 0.0, "head_x": 0.0, "head_z": 0.0, "gaze_x": 0.0}),
        (0.6, {}),
        (1.0, {"body_x": 8.56, "body_z": -4.66, "head_x": -5.86, "head_z": -30.0, "wink": 0.0, "wink_l": 1.0, "gaze_x": -0.2, "gaze_y": 0.39, "smile": 1.0, "mouth": 0.14}),
        (2.0, {}),    ],
}

def build_inputs(s, t):
    hx = s["head_x"] + 1.2 * math.sin(t * 0.9)
    hy = s["head_y"] + 1.0 * math.sin(t * 0.7 + 1.0)
    bx = s["body_x"] + 0.8 * math.sin(t * 1.1)
    by = s["body_y"] + 0.6 * math.sin(t * 0.8 + 2.0)
    blink = 0.05 if (t % 3.6) < 0.12 else 1.0
    eyes = clamp(s["eyes"] * blink, 0.0, 1.0)
    gx = s["gaze_x"] - 0.5 * hx / 30 + 0.15 * math.sin(t * 0.5)
    gy = s["gaze_y"] - 0.5 * hy / 30 + 0.15 * math.cos(t * 0.6)
    return {
        "FaceAngleX": clamp(hx, -30, 30),
        "FaceAngleY": clamp(hy, -30, 30),
        "FaceAngleZ": clamp(s["head_z"], -30, 30),
        "ViLuluBodyX": clamp(bx, -10, 10),
        "ViLuluBodyY": clamp(by, -10, 10),
        "ViLuluBodyZ": clamp(s["body_z"], -10, 10),
        "EyeOpenLeft": clamp(eyes * (1.0 - s["wink_l"]), 0.0, 1.0),
        "EyeOpenRight": clamp(eyes * (1.0 - s["wink"]), 0.0, 1.0),
        "EyeRightX": clamp(gx, -1, 1),
        "EyeRightY": clamp(gy, -1, 1),
        "MouthOpen": clamp(s["mouth"], 0.0, 1.0),
        "MouthSmile": clamp(s["smile"], 0.0, 1.0),
        "ViLuluEyeSmile": clamp(s["eyesmile"], 0.0, 1.0),
        "ViLuluCheek": clamp(s["cheek"], 0.0, 1.0),
        "Brows": clamp(s["brows"], 0.0, 1.0),
        "ViLuluBreath": 0.5 + 0.5 * math.sin(t * 1.6),
    }


def make_msg(values):
    return json.dumps({
        "apiName": "VTubeStudioPublicAPI",
        "apiVersion": "1.0",
        "requestID": "anim" + str(time.time()),
        "messageType": "InjectParameterDataRequest",
        "data": {"faceFound": True, "mode": "set", "parameterValues": [{"id": k, "value": float(v)} for k, v in values.items()]},
    })


async def inject(ws, values):
    await ws.send(make_msg(values))
    await ws.recv()


async def play(ws, frames, cur, t0):
    for dur, kf in frames:
        target = {**cur, **kf}
        steps = max(1, int(dur * FPS))
        for i in range(1, steps + 1):
            t = i / steps
            e = t * t * (3 - 2 * t)
            state = {k: cur[k] + (target[k] - cur[k]) * e for k in target}
            await inject(ws, build_inputs(state, time.time() - t0))
            await asyncio.sleep(1 / FPS)
        cur = target
    return cur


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


async def main():
    ws = await connect()
    t0 = time.time()
    names = list(PRESETS)
    cur = dict(NEUTRAL)
    try:
        while True:
            print()
            for i, name in enumerate(names, 1):
                print(f"  {i}. {name}")
            choice = await ask("pilih 1-{}, q untuk keluar: ".format(len(names)))
            if choice.lower() == "q":
                break
            if not (choice.isdigit() and 1 <= int(choice) <= len(names)):
                continue
            name = names[int(choice) - 1]
            cur = await play(ws, PRESETS[name] + [(1.0, NEUTRAL)], cur, t0)
            cur = dict(NEUTRAL)
    finally:
        await inject(ws, build_inputs(NEUTRAL, 0.0))
        await ws.close()


if __name__ == "__main__":
    asyncio.run(main())














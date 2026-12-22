"""Memutar preset ekspresi sebagai keyframe dan mengirimnya ke MotionDirector sebagai override."""
from __future__ import annotations

import asyncio
from core.telemetry.logger import get_logger
_log = get_logger('avatar.expr')

FPS = 30

NEUTRAL = {"head_x": 0.0, "head_y": 0.0, "head_z": 0.0, "body_x": 0.0, "body_y": 0.0, "body_z": 0.0, "eyes": 1.0, "wink": 0.0, "wink_l": 0.0, "gaze_x": 0.0, "gaze_y": 0.0, "mouth": 0.0, "smile": 0.0, "eyesmile": 0.0, "cheek": 0.0, "brows": 0.5}


def _excited() -> list:
    frames = []
    for i in range(6):
        up = i % 2 == 0
        frames.append((0.35, {"body_y": 9.0 if up else -2.0, "head_y": 12.0 if up else -3.0, "mouth": 0.8 if up else 0.3, "smile": 0.6, "eyesmile": 0.3, "cheek": 1.0, "brows": 1.0, "gaze_y": 0.4 if up else 0.0}))
    frames.append((1.0, {"body_y": 4.0, "head_y": 5.0, "mouth": 0.4, "body_x": 0.0, "head_x": 0.0}))
    return frames


def _explaining() -> list:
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
    "excited": _excited(),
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
    "explaining": _explaining(),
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
        (2.0, {}),
    ],
}


def _load_json_presets() -> tuple:
    import json, os
    path = os.path.join(os.path.dirname(__file__), "..", "..", "data", "avatar", "presets.json")
    try:
        with open(os.path.normpath(path), encoding="utf-8-sig") as fh:
            data = json.load(fh)
        neutral = {k: float(v) for k, v in data["neutral"].items()}
        presets = {}
        for name, frames in data["presets"].items():
            presets[name] = [(float(d), {k: float(v) for k, v in kf.items()}) for d, kf in frames]
        return neutral, presets, True
    except FileNotFoundError:
        _log.error("[EXPR-PLAYER] Presets file not found: %s", path)
        return None, None, False
    except json.JSONDecodeError as exc:
        _log.error("[EXPR-PLAYER] Failed to parse presets.json: %s", exc, exc_info=True)
        return None, None, False
    except Exception as exc:
        _log.error("[EXPR-PLAYER] Unexpected error loading presets: %s", exc, exc_info=True)
        return None, None, False


def to_cubism(s: dict) -> dict:
    smile = s["smile"]
    eyes = s["eyes"]
    return {
        "ParamAngleX": s["head_x"],
        "ParamAngleY": s["head_y"],
        "ParamAngleZ": s["head_z"],
        "ParamBodyAngleX": s["body_x"],
        "ParamBodyAngleY": s["body_y"],
        "ParamBodyAngleZ": s["body_z"],
        "ParamEyeLOpen": eyes * (1.0 - s["wink_l"]),
        "ParamEyeROpen": eyes * (1.0 - s["wink"]),
        "ParamEyeBallX": s["gaze_x"],
        "ParamEyeBallY": s["gaze_y"],
        "ParamMouthOpenY": s["mouth"],
        "ParamMouthForm": 2.0 * smile - 1.0,
        "ParamEyeLSmile": s["eyesmile"],
        "ParamEyeRSmile": s["eyesmile"],
        "ParamCheek": s["cheek"],
        "ParamBrowLY": 2.0 * s["brows"] - 1.0,
        "ParamBrowRY": 2.0 * s["brows"] - 1.0,
    }


_JSON_NEUTRAL, _JSON_PRESETS, _JSON_OK = _load_json_presets()
if _JSON_OK:
    NEUTRAL = _JSON_NEUTRAL
    PRESETS = _JSON_PRESETS
    _log_src = "json"
    _log.info("[PRESET] sumber: json (%d preset)", len(PRESETS))
else:
    _log_src = "kode"
    _log.warning("[PRESET] sumber: kode lama (JSON gagal dimuat)")


class ExpressionPlayer:
    def __init__(self, director) -> None:
        self._director = director
        self._task = None
        self.current = "neutral"

    def trigger(self, name: str) -> None:
        _log.info("[EXPR-PLAYER] trigger: name=%r current=%r", name, self.current)
        if name == "neutral":
            self.stop()
            return
        if name not in PRESETS:
            _log.warning("[EXPR-PLAYER] trigger: unknown preset %r", name)
            return
        if self._task is not None and not self._task.done():
            self._task.cancel()
        self._task = asyncio.create_task(self._play(name))

    def stop(self) -> None:
        _log.info("[EXPR-PLAYER] stop: current=%r", self.current)
        if self._task is not None and not self._task.done():
            self._task.cancel()
        self._task = None
        self.current = "neutral"
        self._director.clear_expression_override()

    async def _play(self, name: str) -> None:
        _log.info("[EXPR-PLAYER] _play start: name=%r", name)
        self.current = name
        cur = dict(NEUTRAL)
        try:
            for dur, kf in PRESETS[name] + [(1.0, NEUTRAL)]:
                target = {**cur, **kf}
                steps = max(1, int(dur * FPS))
                for i in range(1, steps + 1):
                    t = i / steps
                    e = t * t * (3 - 2 * t)
                    state = {k: cur[k] + (target[k] - cur[k]) * e for k in target}
                    self._director.set_expression_override(to_cubism(state))
                    await asyncio.sleep(1 / FPS)
                cur = target
        except asyncio.CancelledError:
            _log.info("[EXPR-PLAYER] _play cancelled: name=%r", name)
            raise
        except Exception as exc:
            _log.error("[EXPR-PLAYER] _play error for %r: %s", name, exc, exc_info=True)
            raise
        finally:
            if self.current == name:
                _log.info("[EXPR-PLAYER] _play finished: name=%r -> neutral", name)
                self.current = "neutral"
                self._director.clear_expression_override()

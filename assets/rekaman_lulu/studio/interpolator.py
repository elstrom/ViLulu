
from typing import Any

PARAM_DEFS: list[dict[str, Any]] = [
    {"id": "ViLuluBodyX", "label": "Body X (Lean)", "min": -10.0, "max": 10.0, "default": 0.0, "step": 0.1, "group": "Body"},
    {"id": "ViLuluBodyY", "label": "Body Y (Nod)", "min": -10.0, "max": 10.0, "default": 0.0, "step": 0.1, "group": "Body"},
    {"id": "ViLuluBodyZ", "label": "Body Z (Tilt)", "min": -10.0, "max": 10.0, "default": 0.0, "step": 0.1, "group": "Body"},
    {"id": "ViLuluBreath", "label": "Breath", "min": 0.0, "max": 1.0, "default": 0.5, "step": 0.01, "group": "Body"},
    {"id": "FaceAngleX", "label": "Head Yaw (X)", "min": -30.0, "max": 30.0, "default": 0.0, "step": 0.5, "group": "Head"},
    {"id": "FaceAngleY", "label": "Head Pitch (Y)", "min": -30.0, "max": 30.0, "default": 0.0, "step": 0.5, "group": "Head"},
    {"id": "FaceAngleZ", "label": "Head Roll (Z)", "min": -30.0, "max": 30.0, "default": 0.0, "step": 0.5, "group": "Head"},
    {"id": "FacePositionX", "label": "Pos X", "min": -15.0, "max": 15.0, "default": 0.0, "step": 0.1, "group": "Position"},
    {"id": "FacePositionY", "label": "Pos Y", "min": -15.0, "max": 15.0, "default": 0.0, "step": 0.1, "group": "Position"},
    {"id": "FacePositionZ", "label": "Zoom (Pos Z)", "min": -10.0, "max": 10.0, "default": 0.0, "step": 0.1, "group": "Position"},
    {"id": "EyeOpenLeft", "label": "Eye Open L", "min": 0.0, "max": 1.0, "default": 1.0, "step": 0.01, "group": "Eyes"},
    {"id": "EyeOpenRight", "label": "Eye Open R", "min": 0.0, "max": 1.0, "default": 1.0, "step": 0.01, "group": "Eyes"},
    {"id": "EyeLeftX", "label": "Eye Gaze X", "min": -1.0, "max": 1.0, "default": 0.0, "step": 0.02, "group": "Eyes"},
    {"id": "EyeLeftY", "label": "Eye Gaze Y", "min": -1.0, "max": 1.0, "default": 0.0, "step": 0.02, "group": "Eyes"},
    {"id": "Brows", "label": "Brows Height", "min": 0.0, "max": 1.0, "default": 0.5, "step": 0.01, "group": "Brows"},
    {"id": "BrowLeftY", "label": "Brow Left Y", "min": 0.0, "max": 1.0, "default": 0.5, "step": 0.01, "group": "Brows"},
    {"id": "BrowRightY", "label": "Brow Right Y", "min": 0.0, "max": 1.0, "default": 0.5, "step": 0.01, "group": "Brows"},
    {"id": "MouthSmile", "label": "Mouth Smile", "min": 0.0, "max": 1.0, "default": 0.0, "step": 0.01, "group": "Expression"},
    {"id": "MouthOpen", "label": "Mouth Open", "min": 0.0, "max": 1.0, "default": 0.0, "step": 0.01, "group": "Expression"},
    {"id": "ViLuluEyeSmile", "label": "Eye Smile", "min": 0.0, "max": 1.0, "default": 0.0, "step": 0.01, "group": "Expression"},
    {"id": "ViLuluCheek", "label": "Cheek Blush", "min": 0.0, "max": 1.0, "default": 0.0, "step": 0.01, "group": "Expression"},
    {"id": "CheekPuff", "label": "Cheek Puff", "min": 0.0, "max": 1.0, "default": 0.0, "step": 0.01, "group": "Expression"},
    {"id": "FaceAngry", "label": "Angry", "min": 0.0, "max": 1.0, "default": 0.0, "step": 0.01, "group": "Expression"},
    {"id": "TongueOut", "label": "Tongue Out", "min": 0.0, "max": 1.0, "default": 0.0, "step": 0.01, "group": "Expression"},
]

DEFAULT_PARAMS: dict[str, float] = {p["id"]: float(p["default"]) for p in PARAM_DEFS}
PARAM_BOUNDS: dict[str, tuple[float, float]] = {p["id"]: (float(p["min"]), float(p["max"])) for p in PARAM_DEFS}


def clamp_param(name: str, val: float) -> float:
    if name in PARAM_BOUNDS:
        lo, hi = PARAM_BOUNDS[name]
        return max(lo, min(hi, float(val)))
    return float(val)


def apply_easing(alpha: float, mode: str) -> float:
    a = max(0.0, min(1.0, float(alpha)))
    if mode == "hold":
        return 0.0
    if mode == "linear":
        return a
    return a * a * (3.0 - 2.0 * a)


def normalize_keyframes(keyframes: list[dict[str, Any]], durasi_detik: float = 15.0) -> list[dict[str, Any]]:
    kfs = [dict(k) for k in (keyframes or [])]
    for idx, kf in enumerate(kfs):
        kf.setdefault("id", f"kf_{idx:03d}")
        kf["waktu"] = round(max(0.0, min(float(durasi_detik), float(kf.get("waktu", 0.0)))), 3)
        kf.setdefault("easing", "ease_in_out")
        kf.setdefault("teks", "")
        kf.setdefault("label", "")
        raw_p = kf.get("params") or {}
        merged = dict(DEFAULT_PARAMS)
        for pk, pv in raw_p.items():
            merged[pk] = round(clamp_param(pk, float(pv)), 4)
        kf["params"] = merged

    kfs.sort(key=lambda x: x["waktu"])
    if not kfs:
        kfs.append({
            "id": "kf_000",
            "waktu": 0.0,
            "easing": "ease_in_out",
            "params": dict(DEFAULT_PARAMS),
            "teks": "",
            "label": "Start Pose",
        })
    elif kfs[0]["waktu"] > 0.0:
        first_params = dict(kfs[0]["params"])
        kfs.insert(0, {
            "id": "kf_000",
            "waktu": 0.0,
            "easing": "ease_in_out",
            "params": first_params,
            "teks": "",
            "label": "Start Pose",
        })
    return kfs


def evaluate_timeline(keyframes: list[dict[str, Any]], t: float) -> dict[str, float]:
    kfs = normalize_keyframes(keyframes, max(t, 1.0))
    t_val = max(0.0, float(t))
    if len(kfs) == 1 or t_val <= kfs[0]["waktu"]:
        res = dict(kfs[0]["params"])
        res["EyeRightX"] = res.get("EyeLeftX", 0.0)
        res["EyeRightY"] = res.get("EyeLeftY", 0.0)
        return res

    if t_val >= kfs[-1]["waktu"]:
        res = dict(kfs[-1]["params"])
        res["EyeRightX"] = res.get("EyeLeftX", 0.0)
        res["EyeRightY"] = res.get("EyeLeftY", 0.0)
        return res

    idx = 0
    for i in range(len(kfs) - 1):
        if kfs[i]["waktu"] <= t_val <= kfs[i + 1]["waktu"]:
            idx = i
            break

    kf_a = kfs[idx]
    kf_b = kfs[idx + 1]
    t_a = float(kf_a["waktu"])
    t_b = float(kf_b["waktu"])
    span = t_b - t_a
    if span <= 1e-6:
        res = dict(kf_b["params"])
    else:
        raw_alpha = (t_val - t_a) / span
        eased = apply_easing(raw_alpha, kf_a.get("easing", "ease_in_out"))
        res = {}
        for k in DEFAULT_PARAMS:
            va = float(kf_a["params"].get(k, DEFAULT_PARAMS[k]))
            vb = float(kf_b["params"].get(k, DEFAULT_PARAMS[k]))
            res[k] = round(va + (vb - va) * eased, 4)

    res["EyeRightX"] = res.get("EyeLeftX", 0.0)
    res["EyeRightY"] = res.get("EyeLeftY", 0.0)
    return res


def build_segments_from_keyframes(keyframes: list[dict[str, Any]], durasi_detik: float) -> list[dict[str, Any]]:
    kfs = normalize_keyframes(keyframes, durasi_detik)
    segmen: list[dict[str, Any]] = []
    last_end = 0.0
    for i, kf in enumerate(kfs):
        teks = (kf.get("teks") or "").strip()
        if not teks:
            continue
        mulai = max(last_end, float(kf["waktu"]))
        aud_dur = float(kf.get("audio_durasi") or 0.0)
        if aud_dur <= 0.0:
            aud_dur = max(1.2, len(teks) * 0.075)
        selesai = min(float(durasi_detik), round(mulai + aud_dur + 0.25, 3))
        if selesai <= mulai:
            continue
        item: dict[str, Any] = {
            "mulai": round(mulai, 3),
            "selesai": round(selesai, 3),
            "teks": teks,
            "keyframe_id": kf.get("id", f"kf_{i:03d}"),
        }
        if kf.get("audio_file"):
            item["audio_file"] = kf["audio_file"]
        segmen.append(item)
        last_end = selesai
    return segmen
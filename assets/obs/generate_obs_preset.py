"""Generate OBS Studio Scene Collection preset & setup files for Project ViLulu.

Creates a complete, ready-to-import OBS Studio Scene Collection JSON and setup
files inside C:/AI/ViLulu/assets/obs matching all scenes, sources, audio
routing, camera input, and WebSocket configurations defined in Project ViLulu.
"""

from __future__ import annotations

import json
import sys
import uuid
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from core.scripts import config

# Nama kamera fisik dari Get-PnpDevice (LRCP USB2.0). Jika OBS tidak menemukan
# kamera saat pertama dibuka, pilih ulang device di properti source Lulu_Cam_Meja.
CAMERA_DEVICE_NAME = "LRCP USB2.0"
CAMERA_SCENE_NAME = "Product Table Cam"

CANVAS_WIDTH = 1080
CANVAS_HEIGHT = 1920
CANVAS_FPS = 60

# OBS bounds_type: 0=NONE, 1=STRETCH, 2=SCALE_INNER, 3=SCALE_OUTER.
# SCALE_OUTER = "cover": sumber 16:9 diskalakan sampai menutup kanvas 9:16 lalu
# di-crop tengah oleh kanvas, jadi tidak ada letterbox/gepeng dan aman kalau
# resolusi device berubah (OBS menghitung ulang scale-nya sendiri).
OBS_BOUNDS_SCALE_OUTER = 3


def _obs_uuid() -> str:
    return str(uuid.uuid4())


def build_scene_collection(output_dir: Path) -> dict:
    overlay_url = f"http://{config.WEB_SERVER_HOST}:{config.WEB_SERVER_PORT}/overlay"
    live2d_viewer_url = f"http://{config.WEB_SERVER_HOST}:{config.WEB_SERVER_PORT}/live2d_viewer.html"
    sfx_banner_path = str(config.BANNER_SFX_FILE_PATH).replace("\\", "/")
    default_bg_path = str(config.OVERLAY_MEDIA_DIR / "default_product.svg").replace("\\", "/")

    sources = [
        {
            "id": "wasapi_input_capture",
            "versioned_id": "wasapi_input_capture",
            "name": "Lulu_TTS_VBCable",
            "uuid": _obs_uuid(),
            "settings": {
                "device_id": "CABLE Output (VB-Audio Virtual Cable)",
                # VB-Cable punya clock sendiri. Device timing OBS pada virtual
                # cable bikin buffer drift -> audio pecah/robotik. Pakai timing
                # default OBS (False).
                "use_device_timing": False,
            },
            "mixers": 1,
            "sync": 0,
            "flags": 0,
            "volume": 1.0,
            "balance": 0.5,
            "enabled": True,
            "muted": False,
            "push-to-mute": False,
            "push-to-mute-delay": 0,
            "push-to-talk": False,
            "push-to-talk-delay": 0,
            "hotkeys": {},
            "deinterlace_mode": 0,
            "deinterlace_field_order": 0,
            # Monitor OFF. ViLulu sudah memutar TTS ke "CABLE Input"; kalau OBS
            # ikut monitor ke device default (nilai 2 = monitor+output) audio
            # yang sama diputar dua kali -> echo/loopback/clipping.
            "monitoring_type": 0,
            # Sengaja TANPA filter. Noise Gate memotong attack/ekor kata dan
            # Limiter menambah pumping; TTS sudah dinormalisasi di Python.
            "filters": [],
        },
        {
            "id": "ffmpeg_source",
            "versioned_id": "ffmpeg_source",
            "name": "SFX_Banner_Pop",
            "uuid": _obs_uuid(),
            "settings": {
                "local_file": sfx_banner_path,
                "looping": False,
                "restart_on_activate": True,
                "close_when_inactive": True,
            },
            "mixers": 2,
            "sync": 0,
            "flags": 0,
            "volume": 0.65,
            "balance": 0.5,
            "enabled": True,
            "muted": False,
            # 0 = output-only. Chime lokal sudah diputar AudioRouter lewat
            # sd.play(); monitor di sini akan membuat SFX berbunyi dua kali.
            "monitoring_type": 0,
        },
        {
            "id": "dshow_input",
            "versioned_id": "dshow_input",
            "name": "Lulu_Cam_Meja",
            "uuid": _obs_uuid(),
            "settings": {
                "video_device_id": CAMERA_DEVICE_NAME,
                "resolution": "1920x1080",
                "hw_decode": True,
                "flip_vertically": False,
                "flip_horizontally": False,
                # Kamera hanya dibuka saat scene-nya aktif: device tidak "busy"
                # saat OBS start dan tidak error kalau kamera belum terpasang.
                "deactivate_when_not_visible": True,
            },
            "mixers": 0,
            "sync": 0,
            "flags": 0,
            "volume": 1.0,
            "balance": 0.5,
            "enabled": True,
            "muted": True,
        },
        {
            # Placeholder di belakang Lulu_Cam_Meja. Kalau LRCP USB2.0 tidak
            # terdeteksi, OBS tidak menampilkan apa pun dan teks ini yang
            # terlihat; kalau kamera hidup, source ini tertutup penuh.
            "id": "text_gdiplus",
            "versioned_id": "text_gdiplus_v3",
            "name": "Camera_Offline_Placeholder",
            "uuid": _obs_uuid(),
            "settings": {
                "text": "📷 Kamera Meja Belum Terhubung\nPeriksa kabel USB kamera LRCP USB2.0",
                "font": {"face": "Segoe UI", "size": 52, "style": "Bold"},
                "align": "center",
                "valign": "center",
                "extents": True,
                "extents_w": CANVAS_WIDTH,
                "extents_h": CANVAS_HEIGHT,
                "extents_wrap": True,
                "color": 4294967295,
                "bk_color": 4279242768,
                "bk_opacity": 255,
            },
            "mixers": 0,
            "sync": 0,
            "flags": 0,
            "volume": 1.0,
            "balance": 0.5,
            "enabled": True,
            "muted": True,
        },
        {
            "id": "game_capture",
            "versioned_id": "game_capture",
            "name": "Lulu_Avatar_VTubeStudio",
            "uuid": _obs_uuid(),
            "settings": {
                "capture_mode": "window",
                "window": "VTube Studio:UnityWndClass:VTube Studio.exe",
                "allow_transparency": True,
                "limit_framerate": True,
                "capture_cursor": False,
                "anti_cheat_hook": True,
            },
            "mixers": 0,
            "sync": 0,
            "flags": 0,
            "volume": 1.0,
            "balance": 0.5,
            "enabled": True,
            "muted": True,
        },
        {
            "id": "browser_source",
            "versioned_id": "browser_source",
            "name": "Lulu_Avatar_WebFallback",
            "uuid": _obs_uuid(),
            "settings": {
                "url": live2d_viewer_url,
                "width": 1080,
                "height": 1920,
                "fps": 60,
                "css": "body { background-color: rgba(0, 0, 0, 0); margin: 0px auto; overflow: hidden; }",
                "shutdown": False,
                "restart_when_active": False,
            },
            "mixers": 0,
            "sync": 0,
            "flags": 0,
            "volume": 1.0,
            "balance": 0.5,
            # Source tetap enabled supaya bisa di-toggle operator sebagai
            # fallback; yang menyembunyikannya adalah "visible": false di scene.
            "enabled": True,
            "muted": True,
        },
        {
            "id": "browser_source",
            "versioned_id": "browser_source",
            "name": "ViLulu_Promo_Overlay",
            "uuid": _obs_uuid(),
            "settings": {
                "url": overlay_url,
                "width": 1080,
                "height": 1920,
                "fps": 60,
                "css": "body { background-color: rgba(0, 0, 0, 0); margin: 0px auto; overflow: hidden; }",
                "shutdown": False,
                "restart_when_active": False,
                "webpage_control_level": 1,
            },
            "mixers": 2,
            "sync": 0,
            "flags": 0,
            "volume": 1.0,
            "balance": 0.5,
            "enabled": True,
            "muted": False,
        },
        {
            "id": "color_source",
            "versioned_id": "color_source_v3",
            "name": "Stage_Backdrop_Gradient",
            "uuid": _obs_uuid(),
            "settings": {
                "color": 4280424235,
                "width": 1080,
                "height": 1920,
            },
            "mixers": 0,
            "sync": 0,
            "flags": 0,
            "volume": 1.0,
            "balance": 0.5,
            "enabled": True,
            "muted": True,
        },
        {
            "id": "image_source",
            "versioned_id": "image_source",
            "name": "Spotlight_Product_Frame",
            "uuid": _obs_uuid(),
            "settings": {
                "file": default_bg_path,
            },
            "mixers": 0,
            "sync": 0,
            "flags": 0,
            "volume": 1.0,
            "balance": 0.5,
            "enabled": True,
            "muted": True,
        },
        {
            "id": "text_gdiplus",
            "versioned_id": "text_gdiplus_v3",
            "name": "FlashSale_Ticker_Text",
            "uuid": _obs_uuid(),
            "settings": {
                "text": "⚡ FLASH SALE LIVE! Cek Etalase Sekarang — Stok Terbatas! ⚡",
                "font": {"face": "Segoe UI", "size": 44, "style": "Bold"},
                "color": 4294967295,
                "bk_color": 4279834879,
                "bk_opacity": 210,
            },
            "mixers": 0,
            "sync": 0,
            "flags": 0,
            "volume": 1.0,
            "balance": 0.5,
            "enabled": True,
            "muted": True,
        },
        {
            "id": "text_gdiplus",
            "versioned_id": "text_gdiplus_v3",
            "name": "BRB_Status_Text",
            "uuid": _obs_uuid(),
            "settings": {
                "text": "Lulu Sebentar Ya Kak! ☕\nSiaran Live Shopping Segera Kembali...",
                "font": {"face": "Segoe UI", "size": 54, "style": "Bold"},
                "align": "center",
                "valign": "center",
                "color": 4294967295,
            },
            "mixers": 0,
            "sync": 0,
            "flags": 0,
            "volume": 1.0,
            "balance": 0.5,
            "enabled": True,
            "muted": True,
        },
    ]

    def _scene_item(
        name: str,
        item_id: int,
        pos_x: float,
        pos_y: float,
        scale_x: float = 1.0,
        scale_y: float = 1.0,
        visible: bool = True,
        *,
        bounds_type: int = 0,
        bounds_w: float = 0.0,
        bounds_h: float = 0.0,
        bounds_align: int = 0,
    ) -> dict:
        return {
            "name": name,
            "source_uuid": next(s["uuid"] for s in sources if s["name"] == name),
            "id": item_id,
            "visible": visible,
            "locked": False,
            "rot": 0.0,
            "pos": {"x": pos_x, "y": pos_y},
            "scale": {"x": scale_x, "y": scale_y},
            "align": 5,
            "bounds_type": bounds_type,
            "bounds_align": bounds_align,
            "bounds": {"x": bounds_w, "y": bounds_h},
            "crop_left": 0,
            "crop_top": 0,
            "crop_right": 0,
            "crop_bottom": 0,
        }

    # Kanvas 1080x1920. Kamera 16:9 memakai bounds SCALE_OUTER 1080x1920 (mode
    # "cover") + bounds_align 0 (tengah): OBS yang menghitung skala dan crop,
    # jadi tidak ada letterbox, gepeng, atau sisa pinggiran saat resolusi device
    # berubah. Avatar VTS tetap scale manual karena ukuran window-nya milik
    # VTube Studio. Lulu_Avatar_WebFallback selalu ada tepat di bawah VTS dalam
    # keadaan hidden, siap di-toggle kalau window VTube Studio belum siap.
    scenes_layout = {
        "Main Host": [
            _scene_item("Stage_Backdrop_Gradient", 1, 0.0, 0.0),
            _scene_item("Lulu_TTS_VBCable", 2, 0.0, 0.0),
            _scene_item("SFX_Banner_Pop", 3, 0.0, 0.0),
            _scene_item("Lulu_Avatar_WebFallback", 4, 40.0, 180.0, 0.92, 0.92, False),
            _scene_item("Lulu_Avatar_VTubeStudio", 5, 40.0, 180.0, 0.92, 0.92, True),
            _scene_item("ViLulu_Promo_Overlay", 6, 0.0, 0.0, 1.0, 1.0, True),
        ],
        CAMERA_SCENE_NAME: [
            _scene_item("Stage_Backdrop_Gradient", 1, 0.0, 0.0),
            _scene_item("Camera_Offline_Placeholder", 2, 0.0, 0.0),
            _scene_item(
                "Lulu_Cam_Meja",
                3,
                0.0,
                0.0,
                1.0,
                1.0,
                True,
                bounds_type=OBS_BOUNDS_SCALE_OUTER,
                bounds_w=CANVAS_WIDTH,
                bounds_h=CANVAS_HEIGHT,
                bounds_align=0,
            ),
            _scene_item("Lulu_Avatar_WebFallback", 4, 40.0, 1240.0, 0.42, 0.42, False),
            _scene_item("Lulu_Avatar_VTubeStudio", 5, 40.0, 1240.0, 0.42, 0.42, True),
            _scene_item("Lulu_TTS_VBCable", 6, 0.0, 0.0),
            _scene_item("SFX_Banner_Pop", 7, 0.0, 0.0),
            _scene_item("ViLulu_Promo_Overlay", 8, 0.0, 0.0, 1.0, 1.0, True),
        ],
        "Product Spotlight": [
            _scene_item("Stage_Backdrop_Gradient", 1, 0.0, 0.0),
            _scene_item("Lulu_TTS_VBCable", 2, 0.0, 0.0),
            _scene_item("SFX_Banner_Pop", 3, 0.0, 0.0),
            _scene_item("Lulu_Avatar_WebFallback", 4, 460.0, 820.0, 0.58, 0.58, False),
            _scene_item("Spotlight_Product_Frame", 5, 140.0, 220.0, 1.25, 1.25, True),
            _scene_item("Lulu_Avatar_VTubeStudio", 6, 460.0, 820.0, 0.58, 0.58, True),
            _scene_item("ViLulu_Promo_Overlay", 7, 0.0, 0.0, 1.0, 1.0, True),
        ],
        "Flash Sale": [
            _scene_item("Stage_Backdrop_Gradient", 1, 0.0, 0.0),
            _scene_item("Lulu_TTS_VBCable", 2, 0.0, 0.0),
            _scene_item("SFX_Banner_Pop", 3, 0.0, 0.0),
            _scene_item("Lulu_Avatar_WebFallback", 4, 60.0, 260.0, 0.85, 0.85, False),
            _scene_item("FlashSale_Ticker_Text", 5, 60.0, 90.0, 1.0, 1.0, True),
            _scene_item("Lulu_Avatar_VTubeStudio", 6, 60.0, 260.0, 0.85, 0.85, True),
            _scene_item("ViLulu_Promo_Overlay", 7, 0.0, 0.0, 1.0, 1.0, True),
        ],
        "BRB Screen": [
            _scene_item("Stage_Backdrop_Gradient", 1, 0.0, 0.0),
            _scene_item("BRB_Status_Text", 2, 120.0, 820.0, 1.0, 1.0, True),
        ],
    }

    scene_sources = []
    for scene_name in config.OBS_SCENE_NAMES:
        scene_sources.append(
            {
                "id": "scene",
                "versioned_id": "scene",
                "name": scene_name,
                "uuid": _obs_uuid(),
                "settings": {
                    "id_counter": len(scenes_layout[scene_name]) + 1,
                    "custom_size": False,
                    "items": scenes_layout[scene_name],
                },
                "mixers": 0,
                "sync": 0,
                "flags": 0,
                "volume": 1.0,
                "balance": 0.5,
                "enabled": True,
                "muted": False,
            }
        )

    return {
        "current_scene": config.OBS_SCENE_NAMES[0],
        "current_program_scene": config.OBS_SCENE_NAMES[0],
        "scene_order": [{"name": name} for name in config.OBS_SCENE_NAMES],
        "name": "ViLulu_LiveShopping_9x16",
        "sources": sources + scene_sources,
        "transitions": [
            {
                "id": "fade_transition",
                "name": "Smooth Fade",
                "settings": {},
            }
        ],
        "current_transition": "Smooth Fade",
        "transition_duration": 250,
    }


def build_profile_ini() -> str:
    return """[General]
Name=ViLulu_9x16_NVENC

[Video]
BaseCX=1080
BaseCY=1920
OutputCX=1080
OutputCY=1920
FPSType=0
FPSCommon=60
ScaleType=lanczos
ColorFormat=NV12
ColorSpace=709
ColorRange=Partial

[Output]
Mode=Advanced

[AdvOut]
TrackIndex=1
RecType=Standard
RecTracks=3
Encoder=jim_nvenc
Rescale=false
ApplyServiceSettings=true

[Audio]
; 48 kHz = format mix internal OBS/VB-Cable. TTS ViLulu tetap 24 kHz mono dan
; di-resample oleh Windows shared-mode saat masuk ke "CABLE Input".
SampleRate=48000
ChannelSetup=Stereo
MonitoringDeviceId=default
MonitoringDeviceName=Default
"""


def _resolve_ws_endpoint() -> tuple[str, int]:
    """Parse host/port from config.OBS_WS_URL, falling back to 127.0.0.1:4455."""
    from urllib.parse import urlsplit

    raw = (config.OBS_WS_URL or "").strip()
    try:
        parts = urlsplit(raw if "://" in raw else f"ws://{raw}")
        host = parts.hostname or "127.0.0.1"
        port = parts.port if parts.port is not None else 4455
    except ValueError:
        return "127.0.0.1", 4455
    if not 1 <= port <= 65535:
        return host, 4455
    return host, port


def build_websocket_config() -> dict:
    _, ws_port = _resolve_ws_endpoint()
    # Format mengikuti plugin config obs-websocket v5
    # (%APPDATA%/obs-studio/plugin_config/obs-websocket/config.json).
    # Password TIDAK pernah ditulis ke disk. Isi lewat env
    # VILULU_OBS_WS_PASSWORD dan ketik password yang sama di
    # OBS: Tools > WebSocket Server Settings.
    return {
        "server_enabled": True,
        "server_port": ws_port,
        "server_password": "",
        "auth_required": bool(config.OBS_WS_PASSWORD),
        "alerts_enabled": False,
    }


def build_setup_manifest() -> dict:
    ws_host, ws_port = _resolve_ws_endpoint()
    return {
        "project": config.APP_NAME,
        "version": config.APP_VERSION,
        "canvas": {"width": CANVAS_WIDTH, "height": CANVAS_HEIGHT, "fps": CANVAS_FPS, "aspect_ratio": "9:16"},
        "websocket": {
            "url": config.OBS_WS_URL,
            "host": ws_host,
            "port": ws_port,
            "password_configured": bool(config.OBS_WS_PASSWORD),
            "password_written_to_disk": False,
            "note": (
                "Samakan port dan password dengan OBS: Tools > WebSocket Server Settings. "
                "Jika VILULU_OBS_WS_PASSWORD diisi, aktifkan Enable Authentication di OBS "
                "dan ketik password yang sama; file ini sengaja tidak menyimpan password."
            ),
            "scenes": list(config.OBS_SCENE_NAMES),
        },
        "camera": {
            "source_name": "Lulu_Cam_Meja",
            "device_name": CAMERA_DEVICE_NAME,
            "scene": CAMERA_SCENE_NAME,
            "source_resolution": "1920x1080",
            "transform": {
                "mode": "bounds_scale_outer_cover",
                "bounds_type": OBS_BOUNDS_SCALE_OUTER,
                "bounds_width": CANVAS_WIDTH,
                "bounds_height": CANVAS_HEIGHT,
                "bounds_align": "center",
            },
            "fallback": {
                "placeholder_source": "Camera_Offline_Placeholder",
                "note": "Placeholder berada di belakang kamera; otomatis terlihat jika LRCP USB2.0 tidak terdeteksi.",
            },
            "deactivate_when_not_visible": True,
        },
        "overlay": {
            "browser_source_name": "ViLulu_Promo_Overlay",
            "url": f"http://{config.WEB_SERVER_HOST}:{config.WEB_SERVER_PORT}/overlay",
            "default_pin_duration_seconds": config.OVERLAY_DEFAULT_PIN_DURATION_SECONDS,
            "max_pin_duration_seconds": config.OVERLAY_MAX_PIN_DURATION_SECONDS,
        },
        "audio_routing": {
            "tts_capture_source": "Lulu_TTS_VBCable",
            "preferred_keywords": list(config.AUDIO_PREFERRED_DEVICE_KEYWORDS),
            "tts_sample_rate": config.AUDIO_SAMPLE_RATE,
            "obs_sample_rate": 48000,
            "monitoring": "off",
            "filters": "none",
            "note": (
                "ViLulu memutar TTS 24 kHz mono ke CABLE Input; OBS hanya menangkap "
                "CABLE Output tanpa filter dan tanpa monitoring agar tidak dobel/pecah. "
                "Set format CABLE Input & CABLE Output di Windows ke 48000 Hz."
            ),
            "track_1": "Lulu Voice Only (Stream + LipSync Isolated)",
            "track_2": "Overlay & Banner SFX",
        },
        "avatar": {
            "renderer": config.AVATAR_RENDERER,
            "vts_ws_url": config.VTS_WS_URL,
            "fallback_source": "Lulu_Avatar_WebFallback",
            "fallback_note": (
                "Jika window VTube Studio belum siap, aktifkan Lulu_Avatar_WebFallback "
                "di panel Sources (posisinya tepat di bawah VTS)."
            ),
            "expressions": config.AVATAR_EXPRESSION_HOTKEYS,
            "motions": config.AVATAR_MOTION_HOTKEYS,
        },
        "chat_bridge": {
            "tiktok_enabled": "tiktok" in config.STREAM_ACTIVE_PLATFORMS,
            "tiktok_unique_id_configured": bool(config.TIKTOK_UNIQUE_ID),
        },
    }


def generate_all(output_dir: Path | None = None) -> Path:
    target_dir = output_dir or (config.ASSETS_DIR / "obs")
    target_dir.mkdir(parents=True, exist_ok=True)

    scene_file = target_dir / "ViLulu_SceneCollection.json"
    scene_file.write_text(
        json.dumps(build_scene_collection(target_dir), indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    profile_dir = target_dir / "profile_ViLulu_9x16_NVENC"
    profile_dir.mkdir(parents=True, exist_ok=True)
    (profile_dir / "basic.ini").write_text(build_profile_ini(), encoding="utf-8")

    ws_file = target_dir / "obs_websocket_v5_config.json"
    ws_file.write_text(
        json.dumps(build_websocket_config(), indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    manifest_file = target_dir / "vilulu_obs_setup.json"
    manifest_file.write_text(
        json.dumps(build_setup_manifest(), indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    return target_dir


if __name__ == "__main__":
    out = generate_all()
    print(f"OBS preset generated at: {out}")
    if config.OBS_WS_PASSWORD:
        print(
            "NOTE: VILULU_OBS_WS_PASSWORD terisi. Password tidak ditulis ke file; "
            "aktifkan Enable Authentication di OBS dan ketik password yang sama."
        )

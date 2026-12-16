"""Manajer independen untuk menyalakan, memeriksa, dan menghentikan komponen ViLulu.

Tidak tergantung pada aplikasi desktop Slint (frontend/dashboard/dashboard.py).
Penggunaan CLI:
  python core/scripts/start_all.py          -> Start All komponen
  python core/scripts/start_all.py --check  -> Cek status semua komponen
  python core/scripts/start_all.py --stop   -> Stop semua komponen
  python core/scripts/start_all.py --json   -> Cetak hasil dalam format JSON
"""

import argparse
import json
import os
import socket
import subprocess
import sys
import time
import urllib.request
from datetime import datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.scripts import config

NL = chr(10)
PY = Path(sys.executable)
if PY.name.lower() == "pythonw.exe" and PY.with_name("python.exe").exists():
    PY = PY.with_name("python.exe")
PYW = PY.with_name("pythonw.exe") if PY.with_name("pythonw.exe").exists() else PY

BRIDGE_DIR = ROOT / "core" / "tools" / "vilulu-bridge" / "server"
LAUNCHER = BRIDGE_DIR / "vilulu_launcher.pyw"
BRIDGE_LOG = BRIDGE_DIR / "bridge.log"
LOOP_LOG = BRIDGE_DIR / "loop.log"
VILULU_LOG = config.MAIN_LOG_FILE_PATH
TUNNEL_LOG = config.CLOUDFLARED_LOG_FILE_PATH
STARTUP_LOG = config.LOGS_DIR / "startup.log"

WEB_PORT = int(config.WEB_SERVER_PORT)
CONTROL_PORT = 8199
LAUNCHER_PORT = 8198
VTS_PORT = 8001
OBS_PORT = 4455
PUBLIC_TUNNEL_HOST = config.CLOUDFLARE_TUNNEL_HOST
PUBLIC_TUNNEL_NAME = config.CLOUDFLARE_TUNNEL_NAME
NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0

OBS_EXE_CANDIDATES = [
    Path(r"C:\Program Files\obs-studioin\64bit\obs64.exe"),
    Path(r"C:\Program Files (x86)\obs-studioin\64bit\obs64.exe"),
]
def _vts_exe_candidates() -> list[Path]:
    override = os.environ.get("VILULU_VTS_EXE", "").strip()
    if override:
        return [Path(override)]
    rel = Path("steamapps") / "common" / "VTube Studio" / "VTube Studio.exe"
    roots: list[Path] = []
    for var in ("ProgramFiles(x86)", "ProgramFiles", "ProgramW6432"):
        base = os.environ.get(var)
        if base:
            roots.append(Path(base) / "Steam")
    for letter in "CDEFGHIJKLMNOPQRSTUVWXYZ":
        drive = Path(letter + ":/")
        if drive.exists():
            roots.append(drive / "SteamLibrary")
            roots.append(drive / "Steam")
    seen: set[str] = set()
    out: list[Path] = []
    for root in roots:
        cand = root / rel
        key = str(cand).lower()
        if key not in seen:
            seen.add(key)
            out.append(cand)
    return out


VTS_EXE_CANDIDATES = _vts_exe_candidates()
OBS_WS_CONFIG = Path(os.path.expandvars(r"%APPDATA%\obs-studio\plugin_config\obs-websocket\config.json"))


def log(message: str, quiet: bool = False) -> None:
    line = f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] {message}"
    if not quiet:
        print(line, flush=True)
    try:
        STARTUP_LOG.parent.mkdir(parents=True, exist_ok=True)
        with STARTUP_LOG.open("a", encoding="utf-8") as fh:
            fh.write(line + NL)
    except OSError:
        pass


def tail(path: Path, lines: int = 6) -> str:
    try:
        text = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return "(log tidak ada)"
    return NL.join("    " + row for row in text[-lines:]) or "(log kosong)"


def port_open(port: int, timeout: float = 0.6) -> bool:
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.settimeout(timeout)
            return sock.connect_ex(("127.0.0.1", port)) == 0
    except OSError:
        return False


def http_json(port: int, path: str, timeout: float = 2.5, method: str = "GET") -> Any:
    req = urllib.request.Request(
        f"http://127.0.0.1:{port}{path}",
        method=method,
        data=b"" if method == "POST" else None,
    )
    with urllib.request.urlopen(req, timeout=timeout) as res:
        raw = res.read().decode("utf-8", errors="replace")
        return json.loads(raw) if raw else {}


def wait_for(check, seconds: float, step: float = 0.8) -> bool:
    deadline = time.time() + seconds
    while time.time() < deadline:
        try:
            if check():
                return True
        except Exception:
            pass
        time.sleep(step)
    return False


def obs_password() -> str:
    try:
        data = json.loads(OBS_WS_CONFIG.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return ""
    return str(data.get("server_password") or "")


def obs_password_mismatch() -> bool:
    env_pwd = os.environ.get("VILULU_OBS_WS_PASSWORD", "")
    return bool(env_pwd) and env_pwd != obs_password()


def obs_password_mismatch() -> bool:
    env_pwd = os.environ.get("VILULU_OBS_WS_PASSWORD", "")
    return bool(env_pwd) and env_pwd != obs_password()


def obs_password_mismatch() -> bool:
    env_pwd = os.environ.get("VILULU_OBS_WS_PASSWORD", "")
    return bool(env_pwd) and env_pwd != obs_password()


def enable_obs_websocket(quiet: bool = False) -> bool:
    try:
        data = json.loads(OBS_WS_CONFIG.read_text(encoding="utf-8"))
    except (OSError, ValueError) as err:
        log(f"  konfigurasi OBS tidak bisa dibaca ({OBS_WS_CONFIG}): {err}", quiet=quiet)
        return False
    if data.get("server_enabled") is True:
        return True
    data["server_enabled"] = True
    try:
        OBS_WS_CONFIG.write_text(json.dumps(data, indent=4), encoding="utf-8")
    except OSError as err:
        log(f"  gagal menulis konfigurasi OBS: {err}", quiet=quiet)
        return False
    log("  WebSocket OBS tadinya mati, sudah dinyalakan di konfigurasinya", quiet=quiet)
    return True


def launch_any(candidates: list[Path], label: str, quiet: bool = False) -> bool:
    exe = next((path for path in candidates if path.exists()), None)
    if exe is None:
        return False
    try:
        subprocess.Popen(
            [str(exe)],
            cwd=str(exe.parent),
            creationflags=NO_WINDOW,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        log(f"  menjalankan {label}: {exe}", quiet=quiet)
        return True
    except OSError as err:
        log(f"  gagal menjalankan {label}: {err}", quiet=quiet)
        return False


def vilulu_at(port: int, timeout: float = 1.5) -> bool:
    if not port_open(port, timeout=0.35):
        return False
    try:
        data = http_json(port, "/api/health", timeout=timeout)
        return isinstance(data, dict) and "component_health" in data and "catalog_count" in data
    except Exception:
        return False


def tunnel_running() -> bool:
    if sys.platform != "win32":
        return False
    ps_cmd = f'if (Get-CimInstance Win32_Process -Filter "Name=\'cloudflared.exe\' AND CommandLine LIKE \'%{PUBLIC_TUNNEL_HOST}%\'") {{ exit 0 }} else {{ exit 1 }}'
    try:
        res = subprocess.run(
            ["powershell", "-NoProfile", "-Command", ps_cmd],
            capture_output=True,
            timeout=8,
            creationflags=NO_WINDOW,
        )
        return res.returncode == 0
    except Exception:
        return False


def ps_kill(filter_clause: str) -> None:
    if sys.platform != "win32":
        return
    cmd = (
        f"Get-CimInstance Win32_Process | Where-Object {{ {filter_clause} }} | "
        "ForEach-Object { taskkill /F /T /PID $.ProcessId 2>$null }"
    )
    try:
        subprocess.run(
            ["powershell", "-NoProfile", "-Command", cmd],
            capture_output=True,
            timeout=15,
            creationflags=NO_WINDOW,
        )
    except Exception:
        pass


def check_components() -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []

    try:
        health = http_json(CONTROL_PORT, "/health", timeout=1.5)
        ok_bridge = bool(health and health.get("ok"))
        detail_bridge = f"aktif (pid {health.get('pid')}, v{health.get('version')})" if ok_bridge else "tidak merespons"
    except Exception:
        ok_bridge = False
        detail_bridge = "mati (port 8199 tertutup)"
    items.append({
        "id": "bridge",
        "name": "Bridge ViLulu",
        "running": ok_bridge,
        "detail": detail_bridge,
        "fatal": True,
    })

    try:
        relay = http_json(CONTROL_PORT, "/relay/status", timeout=1.5)
        ok_relay = bool(relay and relay.get("ready"))
        detail_relay = (
            f"extension tersambung (tab: {relay.get('gemini_tabs')})"
            if ok_relay
            else "extension belum polling / tab Gemini belum aktif"
        )
    except Exception:
        ok_relay = False
        detail_relay = "bridge mati, status relay tidak terbaca"
    items.append({
        "id": "relay",
        "name": "Relay Gemini",
        "running": ok_relay,
        "detail": detail_relay,
        "fatal": False,
    })

    ok_vts = port_open(VTS_PORT)
    items.append({
        "id": "vts",
        "name": "VTube Studio",
        "running": ok_vts,
        "detail": f"aktif di port {VTS_PORT}" if ok_vts else f"port {VTS_PORT} tertutup",
        "fatal": False,
    })

    ok_obs = port_open(OBS_PORT)
    items.append({
        "id": "obs",
        "name": "OBS WebSocket",
        "running": ok_obs,
        "detail": f"aktif di port {OBS_PORT}" if ok_obs else f"port {OBS_PORT} tertutup",
        "fatal": False,
    })

    ok_tunnel = tunnel_running()
    items.append({
        "id": "tunnel",
        "name": "Cloudflare Tunnel",
        "running": ok_tunnel,
        "detail": f"aktif ({PUBLIC_TUNNEL_HOST})" if ok_tunnel else "tidak aktif",
        "fatal": False,
    })

    ok_main = vilulu_at(WEB_PORT)
    if ok_main:
        detail_main = f"aktif di port {WEB_PORT}"
    elif port_open(WEB_PORT):
        detail_main = f"port {WEB_PORT} dipakai aplikasi lain"
    else:
        detail_main = f"mati (port {WEB_PORT} tertutup)"
    items.append({
        "id": "main",
        "name": "ViLulu Server",
        "running": ok_main,
        "detail": detail_main,
        "fatal": True,
    })

    return items


def ensure_bridge(quiet: bool = False) -> dict[str, Any]:
    log("Bridge ViLulu: memeriksa port kontrol 8199...", quiet=quiet)
    try:
        health = http_json(CONTROL_PORT, "/health", timeout=1.5)
        if health and health.get("ok"):
            return {"id": "bridge", "name": "Bridge ViLulu", "running": True, "detail": f"sudah jalan (pid {health.get('pid')})", "fatal": True}
    except Exception:
        pass

    if not LAUNCHER.exists():
        return {"id": "bridge", "name": "Bridge ViLulu", "running": False, "detail": f"launcher tidak ditemukan: {LAUNCHER}", "fatal": True}

    log(f"  menjalankan launcher: {LAUNCHER}", quiet=quiet)
    try:
        subprocess.Popen(
            [str(PYW), str(LAUNCHER)],
            cwd=str(BRIDGE_DIR),
            creationflags=NO_WINDOW,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    except OSError as err:
        return {"id": "bridge", "name": "Bridge ViLulu", "running": False, "detail": f"gagal dijalankan: {err}", "fatal": True}

    if wait_for(lambda: bool(http_json(CONTROL_PORT, "/health", timeout=1.5).get("ok")), 25):
        health = http_json(CONTROL_PORT, "/health", timeout=1.5)
        return {"id": "bridge", "name": "Bridge ViLulu", "running": True, "detail": f"dinyalakan (pid {health.get('pid')})", "fatal": True}

    log("  potongan bridge.log:" + NL + tail(BRIDGE_LOG), quiet=quiet)
    log("  potongan loop.log:" + NL + tail(LOOP_LOG), quiet=quiet)
    return {"id": "bridge", "name": "Bridge ViLulu", "running": False, "detail": "port 8199 tidak terbuka dalam 25 detik", "fatal": True}


def ensure_relay(quiet: bool = False) -> dict[str, Any]:
    try:
        status = http_json(CONTROL_PORT, "/relay/status", timeout=1.5)
    except Exception as err:
        return {"id": "relay", "name": "Relay Gemini", "running": False, "detail": f"status tidak terbaca: {err}", "fatal": False}
    if status.get("ready"):
        return {"id": "relay", "name": "Relay Gemini", "running": True, "detail": f"extension tersambung (tab: {status.get('gemini_tabs')})", "fatal": False}

    log("  extension belum polling, menunggu sampai 8 detik...", quiet=quiet)
    for _ in range(8):
        time.sleep(1)
        try:
            status = http_json(CONTROL_PORT, "/relay/status", timeout=1.5)
            if status.get("ready"):
                return {"id": "relay", "name": "Relay Gemini", "running": True, "detail": f"extension tersambung (tab: {status.get('gemini_tabs')})", "fatal": False}
        except Exception:
            continue

    return {"id": "relay", "name": "Relay Gemini", "running": False, "detail": "extension belum polling (buka Chrome & tab Gemini)", "fatal": False}


def ensure_vts(quiet: bool = False) -> dict[str, Any]:
    if port_open(VTS_PORT):
        return {"id": "vts", "name": "VTube Studio", "running": True, "detail": f"tersambung di port {VTS_PORT}", "fatal": False}
    if launch_any(VTS_EXE_CANDIDATES, "VTube Studio", quiet=quiet) and wait_for(lambda: port_open(VTS_PORT), 45):
        return {"id": "vts", "name": "VTube Studio", "running": True, "detail": f"dinyalakan, port {VTS_PORT} siap", "fatal": False}
    return {"id": "vts", "name": "VTube Studio", "running": False, "detail": f"port {VTS_PORT} tertutup", "fatal": False}


def ensure_obs(quiet: bool = False) -> dict[str, Any]:
    if port_open(OBS_PORT):
        return {"id": "obs", "name": "OBS WebSocket", "running": True, "detail": f"tersambung di port {OBS_PORT}", "fatal": False}
    enabled = enable_obs_websocket(quiet=quiet)
    if not launch_any(OBS_EXE_CANDIDATES, "OBS", quiet=quiet):
        return {"id": "obs", "name": "OBS WebSocket", "running": False, "detail": f"port {OBS_PORT} tertutup dan obs64.exe tidak ditemukan", "fatal": False}
    if wait_for(lambda: port_open(OBS_PORT), 35):
        return {"id": "obs", "name": "OBS WebSocket", "running": True, "detail": f"dinyalakan, port {OBS_PORT} siap", "fatal": False}
    detail = f"port {OBS_PORT} tetap tertutup" if enabled else "konfigurasi WebSocket OBS gagal diaktifkan"
    return {"id": "obs", "name": "OBS WebSocket", "running": False, "detail": detail, "fatal": False}


def ensure_tunnel(quiet: bool = False) -> dict[str, Any]:
    if tunnel_running():
        return {"id": "tunnel", "name": "Cloudflare Tunnel", "running": True, "detail": f"sudah aktif ({PUBLIC_TUNNEL_HOST})", "fatal": False}
    try:
        token = config.CLOUDFLARE_TUNNEL_TOKEN
        if not token:
            tok_res = subprocess.run(
                ["cloudflared", "tunnel", "token", PUBLIC_TUNNEL_NAME],
                capture_output=True,
                text=True,
                timeout=config.CLOUDFLARE_TUNNEL_TIMEOUT_SECONDS,
                creationflags=NO_WINDOW,
            )
            if tok_res.returncode == 0 and tok_res.stdout:
                token = tok_res.stdout.strip().splitlines()[0].strip()
        if not token:
            return {"id": "tunnel", "name": "Cloudflare Tunnel", "running": False, "detail": "token tunnel tidak tersedia", "fatal": False}

        TUNNEL_LOG.parent.mkdir(parents=True, exist_ok=True)
        log_fh = TUNNEL_LOG.open("a", encoding="utf-8")
        subprocess.Popen(
            ["cloudflared", "tunnel", "run", "--url", f"http://127.0.0.1:{WEB_PORT}", "--token", token],
            cwd=str(ROOT),
            stdout=log_fh,
            stderr=subprocess.STDOUT,
            creationflags=NO_WINDOW,
        )
        time.sleep(1.5)
        ok = tunnel_running()
        return {"id": "tunnel", "name": "Cloudflare Tunnel", "running": ok, "detail": f"aktif ({PUBLIC_TUNNEL_HOST})" if ok else "gagal start", "fatal": False}
    except FileNotFoundError:
        return {"id": "tunnel", "name": "Cloudflare Tunnel", "running": False, "detail": "cloudflared tidak ditemukan di PATH", "fatal": False}
    except Exception as err:
        return {"id": "tunnel", "name": "Cloudflare Tunnel", "running": False, "detail": f"error: {err}", "fatal": False}


def ensure_main(quiet: bool = False) -> dict[str, Any]:
    log(f"ViLulu Server: memeriksa port {WEB_PORT}...", quiet=quiet)
    if vilulu_at(WEB_PORT):
        return {"id": "main", "name": "ViLulu Server", "running": True, "detail": f"sudah jalan di port {WEB_PORT}", "fatal": True}
    if port_open(WEB_PORT):
        return {"id": "main", "name": "ViLulu Server", "running": False, "detail": f"port {WEB_PORT} dipakai aplikasi lain", "fatal": True}

    log("  menjalankan main.py...", quiet=quiet)
    try:
        child_env = dict(os.environ)
        pwd = obs_password()
        if pwd:
            child_env["VILULU_OBS_WS_PASSWORD"] = pwd
        subprocess.Popen(
            [str(PY), str(ROOT / "main.py"), "--port", str(WEB_PORT)],
            cwd=str(ROOT),
            env=child_env,
            creationflags=NO_WINDOW,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    except OSError as err:
        return {"id": "main", "name": "ViLulu Server", "running": False, "detail": f"gagal menjalankan main.py: {err}", "fatal": True}

    if wait_for(lambda: vilulu_at(WEB_PORT), 60):
        return {"id": "main", "name": "ViLulu Server", "running": True, "detail": f"dinyalakan di port {WEB_PORT}", "fatal": True}

    log("  potongan vilulu.log:" + NL + tail(VILULU_LOG, 10), quiet=quiet)
    return {"id": "main", "name": "ViLulu Server", "running": False, "detail": f"port {WEB_PORT} tidak siap dalam 60 detik", "fatal": True}


def install_if_needed(quiet: bool = False) -> bool:
    """Jalankan install.bat kalau launcher bridge belum terpasang."""
    if LAUNCHER.exists():
        return True
    bat = ROOT / "install.bat"
    if not bat.exists():
        log(f"  install.bat tidak ditemukan di {bat}", quiet=quiet)
        return False
    log("  launcher bridge belum terpasang, menjalankan install.bat...", quiet=quiet)
    try:
        res = subprocess.run(["cmd", "/c", str(bat)], cwd=str(ROOT), stdin=subprocess.DEVNULL, timeout=900, creationflags=NO_WINDOW)
        ok = res.returncode == 0 and LAUNCHER.exists()
        log("  install.bat selesai" if ok else f"  install.bat gagal (kode {res.returncode})", quiet=quiet)
        return ok
    except (OSError, subprocess.SubprocessError) as err:
        log(f"  gagal menjalankan install.bat: {err}", quiet=quiet)
        return False


def start_all(quiet: bool = False, skip_main: bool = False) -> list[dict[str, Any]]:
    log("=" * 60, quiet=quiet)
    log("Start All ViLulu (independen tanpa Slint)", quiet=quiet)
    items = [
        ensure_bridge(quiet=quiet),
        ensure_relay(quiet=quiet),
        ensure_vts(quiet=quiet),
        ensure_obs(quiet=quiet),
        ensure_tunnel(quiet=quiet),
    ]
    if skip_main:
        ok_main = vilulu_at(WEB_PORT)
        items.append({
            "id": "main",
            "name": "ViLulu Server",
            "running": ok_main,
            "detail": f"aktif di port {WEB_PORT}" if ok_main else "tidak aktif",
            "fatal": True,
        })
    else:
        items.append(ensure_main(quiet=quiet))

    for item in items:
        tag = "[OK]   " if item["running"] else ("[PERINGATAN]" if not item["fatal"] else "[GAGAL]")
        log(f"{tag} {item['name']}: {item['detail']}", quiet=quiet)
    return items


def stop_all(quiet: bool = False, stop_main: bool = True) -> list[dict[str, Any]]:
    log("=" * 60, quiet=quiet)
    log("Stop All ViLulu", quiet=quiet)

    try:
        http_json(LAUNCHER_PORT, "/stop", timeout=2.0, method="POST")
    except Exception:
        pass
    try:
        http_json(CONTROL_PORT, "/shutdown", timeout=2.0, method="POST")
    except Exception:
        pass
    ps_kill(".CommandLine−like′∗vilulubridge.py∗′−or_.CommandLine -like '*vilulu_bridge.py*' -or.CommandLine−like′∗vilulubridge.py∗′−or.CommandLine -like 'vilulu_launcher.pyw'")

    ps_kill(f".Name−eq′cloudflared.exe′−and_.Name -eq 'cloudflared.exe' -and.Name−eq′cloudflared.exe′−and.CommandLine -like '{PUBLIC_TUNNEL_HOST}'")

    if sys.platform == "win32":
        for exe_name in ("obs64.exe", "VTube Studio.exe"):
            try:
                subprocess.run(["taskkill", "/F", "/IM", exe_name], capture_output=True, timeout=10, creationflags=NO_WINDOW)
            except Exception:
                pass

    if stop_main:
        me = os.getpid()
        ps_kill(f"$.ProcessId -ne {me} -and .CommandLine−like′∗ViLulu∗′−and_.CommandLine -like '*ViLulu*' -and.CommandLine−like′∗ViLulu∗′−and_.CommandLine -like 'main.py'")

    time.sleep(0.8)
    items = check_components()
    for item in items:
        state_str = "MASIH AKTIF" if item["running"] else "STOPPED"
        log(f"  [{state_str}] {item['name']}: {item['detail']}", quiet=quiet)
    return items


def main() -> int:
    parser = argparse.ArgumentParser(description="Manajer Komponen ViLulu (Independen)")
    parser.add_argument("--check", action="store_true", help="Cek status semua komponen tanpa menyalakan/mematikan")
    parser.add_argument("--stop", action="store_true", help="Hentikan semua komponen ViLulu")
    parser.add_argument("--json", action="store_true", help="Output hasil sebagai JSON")
    args = parser.parse_args()

    quiet = args.json
    if args.check:
        items = check_components()
        action = "check"
    elif args.stop:
        items = stop_all(quiet=quiet, stop_main=True)
        action = "stop"
    else:
        items = start_all(quiet=quiet, skip_main=False)
        action = "start"

    if args.json:
        print(json.dumps({"ok": True, "action": action, "components": items}, ensure_ascii=False))
        return 0

    if args.check:
        log("-" * 60)
        for item in items:
            tag = "[OK]   " if item["running"] else "[MATI] "
            log(f"{tag} {item['name']}: {item['detail']}")
        active = sum(1 for i in items if i["running"])
        log(f"Status: {active}/{len(items)} komponen aktif.")
        if obs_password_mismatch():
            log("PERINGATAN: env VILULU_OBS_WS_PASSWORD beda dengan password OBS. Hapus env itu atau samakan dengan password di OBS.")
        if obs_password_mismatch():
            log("PERINGATAN: env VILULU_OBS_WS_PASSWORD beda dengan password OBS. Hapus env itu atau samakan dengan password di OBS.")
        if obs_password_mismatch():
            log("PERINGATAN: env VILULU_OBS_WS_PASSWORD beda dengan password OBS. Hapus env itu atau samakan dengan password di OBS.")
        return 0

    if args.stop:
        return 0

    failed = [i for i in items if not i["running"] and i["fatal"]]
    if failed:
        log("Yang perlu diperiksa: " + ", ".join(i["name"] for i in failed))
        return 1
    log("Semua komponen utama siap.")
    return 0


if __name__ == "__main__":
    sys.exit(main())





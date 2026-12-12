"""Nyalakan semua komponen ViLulu dan laporkan statusnya satu per satu.

Setiap langkah dicatat ke data/logs/startup.log dan ke layar. Kalau ada yang gagal,
alasannya ditulis (termasuk potongan log komponen itu), bukan diam-diam.
"""

from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import time
import urllib.request
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
PY = Path(sys.executable)
PYW = PY.with_name("pythonw.exe") if (PY.with_name("pythonw.exe")).exists() else PY
BRIDGE_DIR = ROOT / "core" / "tools" / "vilulu-bridge" / "server"
LAUNCHER = BRIDGE_DIR / "vilulu_launcher.pyw"
BRIDGE_LOG = BRIDGE_DIR / "bridge.log"
LOOP_LOG = BRIDGE_DIR / "loop.log"
VILULU_LOG = ROOT / "data" / "logs" / "vilulu.log"
STARTUP_LOG = ROOT / "data" / "logs" / "startup.log"
# Dipindah dari 8090 ke 2090: 8090 dipakai web-mcp-bridge proyek lain. Bridge 8199/8198 tidak diubah.
WEB_PORT = 2090
CONTROL_PORT = 8199
LAUNCHER_PORT = 8198
NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0

results: list[tuple[str, bool, str, bool]] = []


def log(message: str) -> None:
    line = f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] {message}"
    print(line, flush=True)
    try:
        STARTUP_LOG.parent.mkdir(parents=True, exist_ok=True)
        with STARTUP_LOG.open("a", encoding="utf-8") as fh:
            fh.write(line + "\n")
    except OSError as err:
        print(f"  (gagal menulis log: {err})", flush=True)


def tail(path: Path, lines: int = 6) -> str:
    try:
        text = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return "(log tidak ada)"
    return "\n".join("    " + row for row in text[-lines:]) or "(log kosong)"


def port_open(port: int, timeout: float = 1.0) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(timeout)
        return sock.connect_ex(("127.0.0.1", port)) == 0


def http_json(port: int, path: str, timeout: float = 3.0):
    with urllib.request.urlopen(f"http://127.0.0.1:{port}{path}", timeout=timeout) as res:
        return json.loads(res.read().decode("utf-8"))


def wait_for(check, seconds: float, step: float = 1.0) -> bool:
    deadline = time.time() + seconds
    while time.time() < deadline:
        try:
            if check():
                return True
        except Exception:
            pass
        time.sleep(step)
    return False


def record(name: str, ok: bool, detail: str, fatal: bool = True) -> None:
    results.append((name, ok, detail, fatal))
    tag = "[OK]   " if ok else ("[PERINGATAN]" if not fatal else "[GAGAL]")
    log(f"{tag} {name}: {detail}")


def ensure_bridge() -> None:
    log("Bridge ViLulu: memeriksa port kontrol 8199…")
    try:
        health = http_json(CONTROL_PORT, "/health")
        record("Bridge ViLulu", True, f"sudah jalan (pid {health.get('pid')}, v{health.get('version')})")
        return
    except Exception as err:
        log(f"  bridge belum merespons: {type(err).__name__}: {err}")

    if not LAUNCHER.exists():
        record("Bridge ViLulu", False, f"launcher tidak ditemukan: {LAUNCHER}")
        return

    log(f"  menjalankan launcher: {LAUNCHER}")
    try:
        subprocess.Popen([str(PYW), str(LAUNCHER)], cwd=str(BRIDGE_DIR), creationflags=NO_WINDOW,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError as err:
        record("Bridge ViLulu", False, f"launcher gagal dijalankan: {err}")
        return

    def ready() -> bool:
        return http_json(CONTROL_PORT, "/health", timeout=2).get("ok") is True

    if wait_for(ready, 30):
        health = http_json(CONTROL_PORT, "/health")
        record("Bridge ViLulu", True, f"dinyalakan (pid {health.get('pid')})")
        return

    record("Bridge ViLulu", False, "port 8199 tidak pernah terbuka dalam 30 detik")
    log("  potongan bridge.log:\n" + tail(BRIDGE_LOG))
    log("  potongan loop.log:\n" + tail(LOOP_LOG))
    if not port_open(LAUNCHER_PORT):
        log(f"  launcher (port {LAUNCHER_PORT}) juga tidak jalan — cek apakah Python di {PY} bisa menjalankan {LAUNCHER.name}")


def ensure_relay() -> None:
    try:
        status = http_json(CONTROL_PORT, "/relay/status")
    except Exception as err:
        record("Relay Gemini", False, f"status tidak bisa dibaca: {err}")
        return
    if status.get("ready"):
        record("Relay Gemini", True, f"extension tersambung (tab gemini: {status.get('gemini_tabs')})")
        return

    log("  extension belum polling, menunggu sampai 20 detik (service worker Chrome bisa tidur)…")
    for _ in range(20):
        time.sleep(1)
        try:
            status = http_json(CONTROL_PORT, "/relay/status")
        except Exception:
            continue
        if status.get("ready"):
            record("Relay Gemini", True, f"extension tersambung (tab gemini: {status.get('gemini_tabs')})")
            return

    record("Relay Gemini", False,
           "extension belum polling setelah 20 detik. Buka Chrome, pastikan extension Bridge ViLulu aktif, lalu reload tab Gemini.",
           fatal=False)



OBS_EXE_CANDIDATES = [
    Path(r"C:\Program Files\obs-studio\bin\64bit\obs64.exe"),
    Path(r"C:\Program Files (x86)\obs-studio\bin\64bit\obs64.exe"),
]
VTS_EXE_CANDIDATES = [
    Path(r"C:\Program Files (x86)\Steam\steamapps\common\VTube Studio\VTube Studio.exe"),
    Path(r"C:\Program Files\Steam\steamapps\common\VTube Studio\VTube Studio.exe"),
    Path(r"D:\SteamLibrary\steamapps\common\VTube Studio\VTube Studio.exe"),
]
OBS_WS_CONFIG = Path(os.path.expandvars(r"%APPDATA%\obs-studio\plugin_config\obs-websocket\config.json"))
VTS_PORT = 8001
OBS_PORT = 4455


def obs_password() -> str:
    """Baca password WebSocket OBS dari konfigurasi OBS sendiri (bukan disuruh isi manual)."""
    try:
        data = json.loads(OBS_WS_CONFIG.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return ""
    return str(data.get("server_password") or "")


def enable_obs_websocket() -> bool:
    """Nyalakan WebSocket OBS kalau masih mati. Tidak menyentuh scene atau sumber."""
    try:
        data = json.loads(OBS_WS_CONFIG.read_text(encoding="utf-8"))
    except (OSError, ValueError) as err:
        log(f"  konfigurasi OBS tidak bisa dibaca ({OBS_WS_CONFIG}): {err}")
        return False
    if data.get("server_enabled") is True:
        return True
    data["server_enabled"] = True
    try:
        OBS_WS_CONFIG.write_text(json.dumps(data, indent=4), encoding="utf-8")
    except OSError as err:
        log(f"  gagal menulis konfigurasi OBS: {err}")
        return False
    log("  WebSocket OBS tadinya mati, sudah dinyalakan di konfigurasinya")
    return True


def launch_any(candidates: list[Path], label: str) -> bool:
    exe = next((path for path in candidates if path.exists()), None)
    if exe is None:
        return False
    try:
        subprocess.Popen([str(exe)], cwd=str(exe.parent), creationflags=NO_WINDOW,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        log(f"  menjalankan {label}: {exe}")
        return True
    except OSError as err:
        log(f"  gagal menjalankan {label}: {err}")
        return False


def ensure_vts() -> None:
    if port_open(VTS_PORT):
        token = ROOT / "data" / "vts_token.txt"
        note = "" if token.exists() else " (token belum ada: VTS akan minta izin sekali)"
        record("VTube Studio", True, f"tersambung di port {VTS_PORT}{note}")
        return
    if launch_any(VTS_EXE_CANDIDATES, "VTube Studio") and wait_for(lambda: port_open(VTS_PORT), 60):
        record("VTube Studio", True, f"dinyalakan, port {VTS_PORT} siap")
        return
    record("VTube Studio", False,
           f"port {VTS_PORT} tidak terbuka dan VTube Studio tidak ditemukan. Pasang VTS, atau nyalakan "
           f"Plugin API di setelannya (port {VTS_PORT}).", fatal=False)


def ensure_obs() -> None:
    password = obs_password()
    if port_open(OBS_PORT):
        record("OBS WebSocket", True, f"tersambung di port {OBS_PORT}")
        return
    enabled = enable_obs_websocket()
    if not launch_any(OBS_EXE_CANDIDATES, "OBS"):
        record("OBS WebSocket", False, f"port {OBS_PORT} tertutup dan obs64.exe tidak ditemukan", fatal=False)
        return
    if wait_for(lambda: port_open(OBS_PORT), 45):
        record("OBS WebSocket", True, f"dinyalakan, port {OBS_PORT} siap")
    elif enabled:
        record("OBS WebSocket", False,
               f"OBS jalan tapi port {OBS_PORT} tetap tertutup. Periksa Tools > WebSocket Server Settings.", fatal=False)
    else:
        record("OBS WebSocket", False, f"konfigurasi WebSocket OBS tidak bisa diaktifkan otomatis", fatal=False)


def ensure_main() -> None:
    log(f"ViLulu: memeriksa port web {WEB_PORT}…")
    if port_open(WEB_PORT):
        record("ViLulu (main.py)", True, f"sudah jalan di port {WEB_PORT}")
        return

    log("  menjalankan main.py…")
    try:
        child_env = dict(os.environ)
        pwd = obs_password()
        if pwd:
            child_env["VILULU_OBS_WS_PASSWORD"] = pwd
        subprocess.Popen([str(PY), str(ROOT / "main.py"), "--port", str(WEB_PORT)], cwd=str(ROOT),
                         env=child_env, creationflags=NO_WINDOW,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError as err:
        record("ViLulu (main.py)", False, f"gagal menjalankan main.py: {err}")
        return

    if wait_for(lambda: port_open(WEB_PORT), 60):
        record("ViLulu (main.py)", True, f"dinyalakan di port {WEB_PORT}")
        return

    record("ViLulu (main.py)", False, f"port {WEB_PORT} tidak terbuka dalam 60 detik")
    log("  potongan vilulu.log:\n" + tail(VILULU_LOG, 10))


def dashboard_running() -> bool:
    try:
        out = subprocess.run(["powershell", "-NoProfile", "-Command",
                              "(Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -like '*dashboard.py*' } | Measure-Object).Count"],
                             capture_output=True, text=True, timeout=20, creationflags=NO_WINDOW)
        return int((out.stdout or "0").strip() or 0) > 0
    except Exception:
        return False


def ensure_dashboard() -> None:
    if dashboard_running():
        record("Dashboard", True, "sudah jalan")
        return
    script = ROOT / "dashboard" / "dashboard.py"
    if not script.exists():
        record("Dashboard", False, f"file tidak ada: {script}")
        return
    try:
        subprocess.Popen([str(PYW), str(script)], cwd=str(ROOT), creationflags=NO_WINDOW,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError as err:
        record("Dashboard", False, f"gagal dijalankan: {err}")
        return
    time.sleep(3)
    record("Dashboard", dashboard_running(), "dijalankan" if dashboard_running() else "tidak terdeteksi setelah 3 detik")


def main() -> int:
    log("=" * 60)
    log("Menyalakan ViLulu: bridge -> relay -> aplikasi -> dashboard")
    ensure_bridge()
    ensure_relay()
    ensure_vts()
    ensure_obs()
    ensure_main()
    ensure_dashboard()

    failed = [row for row in results if not row[1] and row[3]]
    warn = [row for row in results if not row[1] and not row[3]]
    log("-" * 60)
    for name, ok, detail, fatal in results:
        tag = "OK   " if ok else ("PERINGATAN" if not fatal else "GAGAL")
        log(f"  {tag}  {name}: {detail}")
    log(f"Ringkasan: {len(results) - len(failed) - len(warn)}/{len(results)} komponen siap, {len(warn)} peringatan.")
    if failed:
        log("Yang perlu diperiksa: " + ", ".join(name for name, _, _, _ in failed))
        log("Detail lengkap ada di data/logs/startup.log dan log masing-masing komponen.")
        return 1
    log("Semua komponen siap.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

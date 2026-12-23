from __future__ import annotations

from collections import deque
import ctypes
import json
import os
import socket
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser
from datetime import timedelta
from pathlib import Path

import slint

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
for p in (str(ROOT_DIR), str(ROOT_DIR / "core"), str(ROOT_DIR / "core" / "scripts")):
    if p not in sys.path:
        sys.path.insert(0, p)

from core.scripts import config
from core.telemetry.logger import get_logger
from core.db.admin_db import get_gemini_tab_target, set_gemini_tab_target

_log = get_logger("control_hub")
SLINT_FILE = Path(__file__).resolve().parent / "app.slint"
LOG_FILE = config.MAIN_LOG_FILE_PATH
TUNNEL_LOG_FILE = config.CLOUDFLARED_LOG_FILE_PATH
PUBLIC_TUNNEL_HOST = config.CLOUDFLARE_TUNNEL_HOST
PUBLIC_TUNNEL_NAME = config.CLOUDFLARE_TUNNEL_NAME
PUBLIC_DASHBOARD_URL = f"https://{PUBLIC_TUNNEL_HOST}/dashboard"


def bring_existing_window_to_front() -> bool:
    """Cari dan tampilkan jendela ViLulu Control Hub yang sudah aktif agar tidak dobel."""
    if sys.platform != "win32":
        return False
    try:
        user32 = ctypes.windll.user32
        target_hwnd = 0

        WNDENUMPROC = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)

        def _enum_cb(hwnd, _lparam):
            nonlocal target_hwnd
            if not user32.IsWindowVisible(hwnd):
                return True
            length = user32.GetWindowTextLengthW(hwnd)
            if length <= 0:
                return True
            buf = ctypes.create_unicode_buffer(length + 1)
            user32.GetWindowTextW(hwnd, buf, length + 1)
            title = buf.value
            if "ViLulu Control Hub" in title:
                target_hwnd = hwnd
                return False
            return True

        user32.EnumWindows(WNDENUMPROC(_enum_cb), 0)
        if target_hwnd:
            user32.ShowWindowAsync(target_hwnd, 9)  # SW_RESTORE
            user32.SetForegroundWindow(target_hwnd)
            return True
    except Exception:
        pass
    return False


class DashboardController:
    def __init__(self, reloaded: bool = False) -> None:
        self.ui = slint.load_file(str(SLINT_FILE)).MainWindow()
        self.server_process: subprocess.Popen | None = None
        self.tunnel_process: subprocess.Popen | None = None
        self._tunnel_log_handle = None
        self.is_running: bool = False
        self.stopping_until: float = 0.0
        self._stderr_tail: deque[str] = deque(maxlen=40)
        self._last_probe_ts: float = 0.0

        self.sync_info_ui()

        self.ui.toggle_server = self.toggle_server
        self.ui.reload_app = self.reload_app
        self.ui.open_web_dashboard = self.open_web_dashboard
        self.ui.gemini_target_changed = self._on_gemini_target_changed
        self.ui.pipeline_mode_changed = self._on_pipeline_mode_changed
        self.pipeline_mode: str = "live_streaming"  # F1-01: default agar perilaku lama tidak berubah
        self.ui.pipeline_mode = self.pipeline_mode
        self._mode_warned: bool = False

        self.log_timer = slint.Timer()
        self.log_timer.start(slint.TimerMode.Repeated, timedelta(milliseconds=200), self.refresh_state)

        if reloaded:
            self._clear_log_file()
            self.ui.log_text = ""
            self.check_existing_server(silent=True)
        else:
            self.check_existing_server(silent=False)
            self.refresh_logs()
            _log.info("ViLulu Control Hub ready. Port: %d", self._port())

    def _port(self) -> int:
        return int(config.WEB_SERVER_PORT)

    def _gateway_url(self) -> str:
        return f"http://{config.WEB_SERVER_HOST}:{self._port()}/dashboard"

    def _clear_log_file(self) -> None:
        try:
            LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
            with open(LOG_FILE, "w", encoding="utf-8") as f:
                f.write("")
        except Exception:
            pass

    def is_port_in_use(self, port: int) -> bool:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.settimeout(0.25)
            return s.connect_ex(("127.0.0.1", port)) == 0

    def is_vilulu_server_running(self, port: int) -> bool:
        if not self.is_port_in_use(port):
            return False
        try:
            url = f"http://127.0.0.1:{port}/api/health"
            with urllib.request.urlopen(url, timeout=0.35) as resp:
                if resp.status != 200:
                    return False
                data = json.loads(resp.read().decode("utf-8", errors="ignore"))
                return isinstance(data, dict) and "component_health" in data and "catalog_count" in data
        except Exception:
            return False

    def _kill_port_listeners(self, port: int) -> list[int]:
        """Kill any process LISTENING on the given local TCP port (Windows)."""
        killed: list[int] = []
        if sys.platform != "win32":
            return killed
        try:
            res = subprocess.run(
                ["netstat", "-ano", "-p", "TCP"],
                capture_output=True,
                text=True,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                timeout=8,
            )
        except Exception as exc:
            _log.error("[SERVER_STOP] Gagal membaca netstat untuk port %d: %s", port, exc)
            return killed
        pids: set[str] = set()
        for line in (res.stdout or "").splitlines():
            if "LISTENING" not in line:
                continue
            parts = line.split()
            if len(parts) < 5:
                continue
            local_addr, pid = parts[1], parts[-1]
            if local_addr.endswith(f":{port}") and pid.isdigit() and pid != "0":
                pids.add(pid)
        for pid in pids:
            try:
                subprocess.run(
                    ["taskkill", "/F", "/T", "/PID", pid],
                    capture_output=True,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                    timeout=8,
                )
                killed.append(int(pid))
            except Exception as exc:
                _log.error("[SERVER_STOP] Gagal menghentikan PID %s (port %d): %s", pid, port, exc)
        if killed:
            _log.info("[SERVER_STOP] Proses pada port %d dihentikan (PID: %s)", port, ", ".join(str(p) for p in killed))
        return killed

    def is_tunnel_running(self) -> bool:
        if self.tunnel_process is not None and self.tunnel_process.poll() is None:
            return True
        if sys.platform != "win32":
            return False
        try:
            res = subprocess.run(
                [
                    "powershell",
                    "-NoProfile",
                    "-Command",
                    f"if (Get-CimInstance Win32_Process -Filter \"Name='cloudflared.exe' AND CommandLine LIKE '%tunnel%run%'\") {{ exit 0 }} else {{ exit 1 }}",
                ],
                capture_output=True,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            return res.returncode == 0
        except Exception:
            return False

    def _append_tunnel_log(self, message: str) -> None:
        try:
            TUNNEL_LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
            ts = time.strftime("%Y-%m-%d %H:%M:%S")
            with open(TUNNEL_LOG_FILE, "a", encoding="utf-8") as fh:
                fh.write(f"[{ts}] {message}\n")
        except Exception as exc:
            _log.warning("[TUNNEL_LOG_ERROR] Gagal menulis %s: %s", TUNNEL_LOG_FILE, exc)

    def start_tunnel(self) -> None:
        if self.is_tunnel_running():
            _log.info("[TUNNEL] Cloudflare Tunnel (%s) sudah aktif.", PUBLIC_TUNNEL_HOST)
            self._append_tunnel_log(f"[INFO] Tunnel sudah aktif untuk {PUBLIC_TUNNEL_HOST}.")
            return
        try:
            token = config.CLOUDFLARE_TUNNEL_TOKEN
            cfg_file = Path.home() / ".cloudflared" / f"config-{PUBLIC_TUNNEL_NAME}.yml"
            if not token and not cfg_file.exists():
                tok_res = subprocess.run(
                    ["cloudflared", "tunnel", "token", PUBLIC_TUNNEL_NAME],
                    capture_output=True,
                    text=True,
                    timeout=config.CLOUDFLARE_TUNNEL_TIMEOUT_SECONDS,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
                if tok_res.returncode == 0 and tok_res.stdout:
                    token = tok_res.stdout.strip().splitlines()[0].strip()
                if not token:
                    err_detail = (tok_res.stderr or tok_res.stdout or "no output").strip()
                    self._append_tunnel_log(
                        f"[ERROR] Gagal mengambil token tunnel '{PUBLIC_TUNNEL_NAME}' (rc={tok_res.returncode}): {err_detail}"
                    )
                    _log.warning(
                        "[TUNNEL_SKIP] Token cloudflared untuk %s gagal diambil (lihat %s).",
                        PUBLIC_TUNNEL_HOST,
                        TUNNEL_LOG_FILE.name,
                    )
                    return

            TUNNEL_LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
            if self._tunnel_log_handle is not None:
                try:
                    self._tunnel_log_handle.close()
                except Exception:
                    pass
            self._tunnel_log_handle = open(TUNNEL_LOG_FILE, "a", encoding="utf-8")
            self._append_tunnel_log(f"[INFO] Menjalankan cloudflared tunnel untuk {PUBLIC_TUNNEL_HOST} -> 127.0.0.1:{self._port()}")
            self.tunnel_process = subprocess.Popen(
                [
                    "cloudflared",
                    "tunnel",
                    "--config",
                    str(cfg_file),
                    "run",
                ],
                cwd=str(ROOT_DIR),
                stdout=self._tunnel_log_handle,
                stderr=subprocess.STDOUT,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            _log.info("[TUNNEL_OK] Cloudflare Tunnel aktif -> %s (log: %s)", PUBLIC_DASHBOARD_URL, TUNNEL_LOG_FILE.name)
        except FileNotFoundError:
            self._append_tunnel_log("[ERROR] Perintah cloudflared tidak ditemukan di PATH.")
            _log.warning("[TUNNEL_SKIP] Perintah cloudflared tidak ditemukan di PATH.")
        except Exception as exc:
            self._append_tunnel_log(f"[ERROR] Gagal menjalankan cloudflared: {exc}")
            _log.error("[TUNNEL_ERROR] Gagal menjalankan cloudflared: %s", exc)

    def stop_tunnel(self) -> None:
        if self.tunnel_process is not None:
            try:
                subprocess.run(
                    ["taskkill", "/F", "/T", "/PID", str(self.tunnel_process.pid)],
                    capture_output=True,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
            except Exception:
                pass
            self.tunnel_process = None
        if self._tunnel_log_handle is not None:
            try:
                self._tunnel_log_handle.close()
            except Exception:
                pass
            self._tunnel_log_handle = None
        if sys.platform == "win32":
            ps_kill = (
                f"Get-CimInstance Win32_Process -Filter \"Name='cloudflared.exe' AND CommandLine LIKE '%tunnel%run%'\" | "
                "ForEach-Object { taskkill /F /T /PID $_.ProcessId 2>$null }"
            )
            try:
                subprocess.run(
                    ["powershell", "-NoProfile", "-Command", ps_kill],
                    capture_output=True,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
            except Exception:
                pass

    def _set_running_ui(self, running: bool) -> None:
        self.is_running = running
        if running:
            self.ui.server_status = "RUNNING"
            self.ui.button_label = "Stop Server"
            self.ui.status_color = slint.Color("#10b981")
            self.ui.button_color = slint.Color("#ef4444")
        else:
            self.ui.server_status = "STOPPED"
            self.ui.button_label = "Start Server"
            self.ui.status_color = slint.Color("#ef4444")
            self.ui.button_color = slint.Color("#10b981")

    def sync_info_ui(self) -> None:
        self.ui.gateway_url = self._gateway_url()
        self.ui.tunnel_url = PUBLIC_DASHBOARD_URL
        self.ui.gemini_tab_target = get_gemini_tab_target()
        self.ui.engine_info = f"LLM: {config.LLM_PROVIDER} | TTS: {config.TTS_ACTIVE_ENGINE}"

    def _on_gemini_target_changed(self, value: str) -> None:
        clean = set_gemini_tab_target(value)
        if self.is_running:
            body = json.dumps({'value': clean}).encode('utf-8')
            req = urllib.request.Request(f'http://127.0.0.1:{self._port()}/api/settings/gemini-target', data=body, method='POST', headers={'Content-Type': 'application/json'})
            try:
                urllib.request.urlopen(req, timeout=5).read()
            except Exception as exc:
                _log.warning('[GEMINI_TARGET] gagal kirim ke server: %s', exc)
    def check_existing_server(self, silent: bool = False) -> None:
        port = self._port()
        if self.is_vilulu_server_running(port):
            self._set_running_ui(True)
            if not silent:
                _log.info("[PORT_ACTIVE] Terdeteksi server ViLulu SUDAH BERJALAN di port %d.", port)
                _log.info("[READY] ViLulu Live Agent SIAP! (Dashboard: %s | Public: %s)", self._gateway_url(), PUBLIC_DASHBOARD_URL)
            if not self.is_tunnel_running():
                threading.Thread(target=self.start_tunnel, daemon=True).start()
        elif self.is_port_in_use(port) and not silent:
            _log.warning("[PORT_CONFLICT] Port %d sedang dipakai aplikasi lain (bukan ViLulu).", port)

    def open_web_dashboard(self) -> None:
        url = self._gateway_url()
        _log.info("[WEB_UI] Membuka %s", url)
        webbrowser.open(url)

    def toggle_server(self) -> None:
        if not self.is_running:
            self.start_server()
        else:
            self.stop_server()

    def _on_pipeline_mode_changed(self, value: str) -> None:
        if value not in ("live_streaming", "content_recording"):
            _log.warning("[PIPELINE_MODE] nilai tidak dikenal: %s", value)
            return
        if value == self.pipeline_mode:
            return
        self.pipeline_mode = value
        _log.info("[PIPELINE_MODE] Mode dipilih: %s", value)
        if self.is_running and not self._mode_warned:
            self._mode_warned = True
            _log.warning("[PIPELINE_MODE] Server sedang berjalan; mode %s berlaku setelah di-start ulang.", value)

    def _attach_start(self, port: int) -> None:
        import urllib.request
        for path in ("/api/system/start", f"/api/pipeline/start?mode={self.pipeline_mode}"):
            try:
                req = urllib.request.Request(f"http://127.0.0.1:{port}{path}", method="POST", data=b"")
                urllib.request.urlopen(req, timeout=120).read()
                _log.info("[ATTACH] %s berhasil", path)
            except Exception as exc:
                _log.error("[ATTACH_ERROR] %s gagal: %s", path, exc)

    def start_server(self) -> None:
        port = self._port()
        if self.is_running or self.is_vilulu_server_running(port):
            self._set_running_ui(True)
            threading.Thread(target=self._attach_start, args=(port,), daemon=True).start()
            return
        if self.is_port_in_use(port):
            _log.error("[PORT_CONFLICT] Port %d sedang dipakai aplikasi lain (bukan ViLulu).", port)
            return

        # Kill any existing processes on ViLulu ports before starting
        if sys.platform == "win32":
            try:
                subprocess.run(
                    ["taskkill", "/F", "/FI", "IMAGENAME eq python.exe", "/FI", "WINDOWTITLE eq *ViLulu*"],
                    capture_output=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)
                )
                subprocess.run(
                    ["taskkill", "/F", "/FI", "IMAGENAME eq pythonw.exe", "/FI", "WINDOWTITLE eq *ViLulu*"],
                    capture_output=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)
                )
            except Exception:
                pass

        self.stopping_until = 0.0
        self._stderr_tail.clear()
        self._mode_warned = False
        self._clear_log_file()

        _log.info("[SERVER_START] Menyiapkan ViLulu pipeline pada 127.0.0.1:%d...", port)
        self._set_running_ui(True)

        python_exe = sys.executable
        if python_exe.lower().endswith("pythonw.exe"):
            cand = python_exe[:-11] + "python.exe"
            if os.path.exists(cand):
                python_exe = cand

        cmd = [python_exe, str(ROOT_DIR / "main.py"), "--port", str(port), "--mode", self.pipeline_mode]

        env_vars = os.environ.copy()
        env_vars["PYTHONUNBUFFERED"] = "1"
        env_vars["VILULU_WMB_RELAY_TAB_TARGET"] = str(self.ui.gemini_tab_target or "").strip()
        existing_pp = env_vars.get("PYTHONPATH", "")
        env_vars["PYTHONPATH"] = f"{ROOT_DIR / 'core' / 'scripts'};{ROOT_DIR / 'core'};{existing_pp}"

        try:
            proc = subprocess.Popen(
                cmd,
                cwd=str(ROOT_DIR),
                env=env_vars,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
                text=True,
                encoding="utf-8",
                errors="replace",
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            self.server_process = proc
            _log.info("[SPAWN] ViLulu main.py berjalan (PID=%d) pada %s", proc.pid, self._gateway_url())
        except Exception as exc:
            self._set_running_ui(False)
            _log.error("[SERVER_SPAWN_ERROR] Gagal menjalankan main.py: %s", exc)
            return

        def _drain_stderr() -> None:
            if proc.stderr is None:
                return
            try:
                for line in proc.stderr:
                    clean = line.rstrip()
                    if clean:
                        self._stderr_tail.append(clean)
            except Exception:
                pass

        threading.Thread(target=_drain_stderr, daemon=True).start()

        def _startup_monitor() -> None:
            for _ in range(240):
                if proc.poll() is not None:
                    return
                if self.is_vilulu_server_running(port):
                    self.start_tunnel()
                    _log.info("=" * 60)
                    _log.info("[READY] ViLulu AI Live Stream Shopping Agent SIAP!")
                    _log.info("   Dashboard  : %s", self._gateway_url())
                    _log.info("   Public URL : %s", PUBLIC_DASHBOARD_URL)
                    _log.info("   LLM / TTS  : %s | %s", config.LLM_PROVIDER, config.TTS_ACTIVE_ENGINE)
                    _log.info("=" * 60)
                    return
                time.sleep(0.5)
            if proc.poll() is None:
                _log.warning("[STARTUP_WAIT] Server masih inisialisasi pada port %d...", port)

        threading.Thread(target=_startup_monitor, daemon=True).start()

    def stop_server(self) -> None:
        port = self._port()
        if not self.is_running and self.server_process is None and not self.is_vilulu_server_running(port):
            return

        self.stopping_until = time.monotonic() + 3.0
        _log.info("[SERVER_STOP] Menghentikan server ViLulu & Cloudflare Tunnel...")
        self._set_running_ui(False)

        proc = self.server_process
        self.server_process = None

        def _stop_worker() -> None:
            if proc is not None:
                try:
                    if sys.platform == "win32":
                        subprocess.run(
                            ["taskkill", "/F", "/T", "/PID", str(proc.pid)],
                            capture_output=True,
                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                        )
                    else:
                        proc.terminate()
                        proc.wait(timeout=2)
                except Exception:
                    try:
                        proc.kill()
                    except Exception:
                        pass
            if sys.platform == "win32":
                ps_kill = (
                    "Get-CimInstance Win32_Process -Filter \"Name='python.exe' OR Name='pythonw.exe'\" | "
                    "Where-Object { $_.CommandLine -like '*ViLulu*' -and $_.CommandLine -like '*main.py*' } | "
                    "ForEach-Object { taskkill /F /T /PID $_.ProcessId 2>$null }"
                )
                try:
                    subprocess.run(
                        ["powershell", "-NoProfile", "-Command", ps_kill],
                        capture_output=True,
                        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                    )
                except Exception:
                    pass
                # Kill by port as well: works even if main.py was started outside Slint (e.g. run_vilulu.bat)
                for _attempt in range(3):
                    killed = self._kill_port_listeners(port) + self._kill_port_listeners(8765)
                    if not killed:
                        break
                    time.sleep(0.5)
            self.stop_tunnel()

        threading.Thread(target=_stop_worker, daemon=True).start()

    def refresh_state(self) -> None:
        self.refresh_logs()
        if time.monotonic() < self.stopping_until:
            return
        port = self._port()

        if self.server_process is not None:
            poll_result = self.server_process.poll()
            if poll_result is not None:
                _log.warning("[SERVER_EXIT] Proses ViLulu berhenti (Exit Code: %s)", poll_result)
                if poll_result != 0 and self._stderr_tail:
                    for err_line in list(self._stderr_tail)[-15:]:
                        _log.error("[STDERR] %s", err_line)
                self.server_process = None
                self._set_running_ui(False)
            elif not self.is_running:
                self._set_running_ui(True)
        else:
            now = time.monotonic()
            if now - self._last_probe_ts < 1.5:
                return
            self._last_probe_ts = now
            alive = self.is_vilulu_server_running(port)
            if alive and not self.is_running:
                self._set_running_ui(True)
            elif not alive and self.is_running:
                self._set_running_ui(False)

    def refresh_logs(self) -> None:
        try:
            if LOG_FILE.exists():
                content = LOG_FILE.read_text(encoding="utf-8", errors="ignore").replace("\x00", "")
                lines = content.splitlines(keepends=True)
                new_text = "".join(lines[-300:]) if len(lines) > 300 else content
                if new_text != self.ui.log_text:
                    if new_text:
                        was_empty = not self.ui.log_text or "Klik 'Start Server'" in self.ui.log_text
                        self.ui.log_text = new_text
                        if was_empty:
                            self.ui.scroll_to_bottom()
                    elif self.ui.log_text and "Klik 'Start Server'" not in self.ui.log_text:
                        self.ui.log_text = ""
        except Exception:
            pass

    def reload_app(self) -> None:
        try:
            self.log_timer.stop()
        except Exception:
            pass
        self._clear_log_file()
        self.ui.log_text = ""

        python_exe = sys.executable
        if not python_exe.lower().endswith("pythonw.exe"):
            pythonw = os.path.join(os.path.dirname(python_exe), "pythonw.exe")
            if os.path.exists(pythonw):
                python_exe = pythonw

        creationflags = getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
        subprocess.Popen(
            [python_exe, os.path.abspath(__file__), "--reloaded"],
            cwd=str(ROOT_DIR),
            creationflags=creationflags,
            close_fds=True,
        )
        slint.quit_event_loop()
        os._exit(0)

    def run(self) -> None:
        self.ui.run()


if __name__ == "__main__":
    reloaded = "--reloaded" in sys.argv
    if not reloaded and bring_existing_window_to_front():
        sys.exit(0)
    controller = DashboardController(reloaded=reloaded)
    controller.run()

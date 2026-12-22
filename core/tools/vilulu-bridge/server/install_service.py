#!/usr/bin/env python3
from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
BRIDGE = HERE / "vilulu_bridge.py"
CONFIG = HERE / "servers.json"
LOG = HERE / "bridge.log"
LAUNCHER = HERE / "vilulu_launcher.pyw"
NAME = "WebMCPBridge-" + hashlib.sha1(str(HERE).lower().encode("utf-8")).hexdigest()[:6]

def default_config() -> dict:
    py = sys.executable
    return {
        "control_port": 2199,
        "servers": [
            {"name": "my-mcp", "port": 2191, "command": [py, "-m", "my_mcp_server"]},
            {"name": "demo", "port": 2193, "command": [py, str(HERE / "examples" / "demo_mcp_server.py")]},
        ]
    }

def ensure_config(dry: bool) -> None:
    if CONFIG.exists():
        print(f"• Using existing configuration: {CONFIG}")
        return
    print(f"• Creating {CONFIG} (edit it to add more servers)")
    if not dry:
        CONFIG.write_text(json.dumps(default_config(), indent=2, ensure_ascii=False), encoding="utf-8")

def launcher_command(windowless: bool = False) -> list[str]:
    py = sys.executable
    if windowless and sys.platform == "win32":
        pyw = Path(py).with_name("pythonw.exe")
        py = str(pyw) if pyw.exists() else py
    return [py, str(LAUNCHER)]

def _ports() -> tuple[int, int]:
    try:
        cfg = json.loads(CONFIG.read_text(encoding="utf-8-sig"))
    except Exception:
        cfg = {}
    return int(cfg.get("control_port", 2199)), int(cfg.get("launcher_port", 2198))

def _post(port: int, path: str, timeout: float = 4) -> bool:
    try:
        req = urllib.request.Request(f"http://127.0.0.1:{port}{path}", method="POST", data=b"")
        with urllib.request.urlopen(req, timeout=timeout):
            return True
    except Exception:
        return False

def start_launcher() -> None:
    control, launcher = _ports()
    if _post(launcher, "/restart"):
        print("-> Launcher already running: bridge restarted.")
        return
    _post(control, "/shutdown")
    time.sleep(1.5)
    flags = 0
    if sys.platform == "win32":
        flags = 0x00000008 | 0x00000200 | 0x08000000
    ERRF = open(HERE / "launcher_err.log", "a", encoding="utf-8")
    proc = subprocess.Popen(launcher_command(windowless=True), cwd=str(HERE), creationflags=flags, close_fds=True,
                            stdin=subprocess.DEVNULL, stdout=ERRF, stderr=ERRF)
    print("-> Launcher started in the background.")
    # Check if process is still alive after a short delay
    time.sleep(1.0)
    if proc.poll() is not None:
        ERRF.close()
        with open(HERE / "launcher_err.log", "r", encoding="utf-8") as f:
            err_content = f.read()
        print(f"[ERROR] Launcher process exited with code {proc.returncode}. Check {HERE / 'launcher_err.log'}")
        if err_content:
            print(f"  Last error log: {err_content[-500:]}")

def stop_launcher() -> None:
    control, launcher = _ports()
    _post(launcher, "/quit")
    _post(control, "/shutdown")

def restart_bridge() -> int:
    cmd = [sys.executable, str(BRIDGE), "--config", str(CONFIG), "--log-file", str(LOG), "--restart"]
    return subprocess.run(cmd).returncode

def bridge_command(windowless: bool = False) -> list[str]:
    py = sys.executable
    if windowless and sys.platform == "win32":
        pyw = Path(py).with_name("pythonw.exe")
        py = str(pyw) if pyw.exists() else py
    return [py, str(BRIDGE), "--config", str(CONFIG), "--log-file", str(LOG)]

TASK_NAME = NAME + "Launcher"
MARKERS = ("vilulu_launcher", "vilulu_bridge")

def _canon(path) -> str:
    return str(path or "").lower().replace("\\", "/").rstrip("/")

def _ps(script: str, timeout: int = 45) -> tuple[int, str]:
    res = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
                         capture_output=True, text=True, timeout=timeout, creationflags=0x08000000 if sys.platform == "win32" else 0)
    if res.returncode != 0 and res.stderr:
        # Log stderr for failed commands
        sys.stderr.write(f"[PowerShell] stderr: {res.stderr[:500]}\n")
    return res.returncode, (res.stdout or "").strip()

def _ps_quote(value: str) -> str:
    return "'" + str(value).replace("'", "''") + "'"

def register_task(dry: bool) -> None:
    if sys.platform != "win32":
        return
    cmd = launcher_command(windowless=True)
    print(f"• Registering scheduled task {TASK_NAME} (retries every minute)")
    if dry:
        return
    script = (
        "$a = New-ScheduledTaskAction -Execute %s -Argument %s -WorkingDirectory %s; "
        "$t = New-ScheduledTaskTrigger -AtLogOn -User $env:USERNAME; "
        "$s = New-ScheduledTaskSettingsSet -RestartCount 999 -RestartInterval (New-TimeSpan -Minutes 1) -ExecutionTimeLimit ([TimeSpan]::Zero) "
        "-StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -MultipleInstances IgnoreNew; "
        "Register-ScheduledTask -TaskName %s -Action $a -Trigger $t -Settings $s -Force | Out-Null"
    ) % (_ps_quote(cmd[0]), _ps_quote('"%s"' % cmd[1]), _ps_quote(str(HERE)), _ps_quote(TASK_NAME))
    code, out = _ps(script)
    if code != 0:
        print(f"  [ERROR] Failed to register scheduled task (exit code {code}): {out[:500]}")
        print(f"  (the Startup folder entry is still active as fallback)")

def unregister_task(dry: bool) -> None:
    if sys.platform == "win32" and not dry:
        _ps("Unregister-ScheduledTask -TaskName %s -Confirm:$false -ErrorAction SilentlyContinue" % _ps_quote(TASK_NAME), 20)

def windows_startup_file() -> Path:
    return Path(os.environ["APPDATA"]) / "Microsoft/Windows/Start Menu/Programs/Startup" / f"{NAME}.vbs"

def install_windows(dry: bool) -> None:
    cmd = " ".join(f'""{part}""' for part in launcher_command(windowless=True))
    script = f'CreateObject("Wscript.Shell").Run "{cmd}", 0, False\n'
    target = windows_startup_file()
    print(f"• Registering auto-start: {target}")
    if dry:
        register_task(dry)
        return
    target.write_text(script, encoding="utf-8")
    register_task(dry)
    (HERE / ".paused").unlink(missing_ok=True)
    start_launcher()

def uninstall_windows(dry: bool) -> None:
    target = windows_startup_file()
    print(f"• Removing {target}")
    if not dry:
        target.unlink(missing_ok=True)
        unregister_task(dry)
        stop_launcher()
        subprocess.run(["taskkill", "/F", "/FI", "WINDOWTITLE eq vilulu_bridge*"], capture_output=True)

def mac_plist() -> Path:
    return Path.home() / "Library/LaunchAgents/com.webmcpbridge.plist"

def install_macos(dry: bool) -> None:
    args = "".join(f"<string>{a}</string>" for a in bridge_command())
    plist = (
        '<?xml version="1.0" encoding="UTF-8"?><!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" '
        '"http://www.apple.com/DTDs/PropertyList-1.0.dtd"><plist version="1.0"><dict>'
        "<key>Label</key><string>com.webmcpbridge</string>"
        f"<key>ProgramArguments</key><array>{args}</array>"
        "<key>RunAtLoad</key><true/><key>KeepAlive</key><true/></dict></plist>"
    )
    print(f"• Registering LaunchAgent: {mac_plist()}")
    if dry:
        return
    mac_plist().parent.mkdir(parents=True, exist_ok=True)
    mac_plist().write_text(plist, encoding="utf-8")
    subprocess.run(["launchctl", "unload", str(mac_plist())], capture_output=True)
    subprocess.run(["launchctl", "load", "-w", str(mac_plist())], check=True)

def uninstall_macos(dry: bool) -> None:
    print(f"• Removing {mac_plist()}")
    if not dry:
        subprocess.run(["launchctl", "unload", str(mac_plist())], capture_output=True)
        mac_plist().unlink(missing_ok=True)

def linux_unit() -> Path:
    return Path.home() / ".config/systemd/user/web-mcp-bridge.service"

def install_linux(dry: bool) -> None:
    exec_start = " ".join(f'"{a}"' for a in bridge_command())
    unit = (
        "[Unit]\nDescription=Bridge ViLulu\n\n"
        f"[Service]\nExecStart={exec_start}\nRestart=always\nRestartSec=3\n\n"
        "[Install]\nWantedBy=default.target\n"
    )
    print(f"• Registering systemd user service: {linux_unit()}")
    if dry:
        return
    linux_unit().parent.mkdir(parents=True, exist_ok=True)
    linux_unit().write_text(unit, encoding="utf-8")
    subprocess.run(["systemctl", "--user", "daemon-reload"], check=True)
    subprocess.run(["systemctl", "--user", "enable", "--now", "web-mcp-bridge.service"], check=True)

def uninstall_linux(dry: bool) -> None:
    print(f"• Removing {linux_unit()}")
    if not dry:
        subprocess.run(["systemctl", "--user", "disable", "--now", "web-mcp-bridge.service"], capture_output=True)
        linux_unit().unlink(missing_ok=True)

def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    parser = argparse.ArgumentParser(description="Installs the MCP bridge as an auto-start service.")
    parser.add_argument("--uninstall", action="store_true", help="Removes the auto-start")
    parser.add_argument("--dry-run", action="store_true", help="Muestra los pasos sin ejecutarlos")
    parser.add_argument("--restart", action="store_true", help="Restarts the bridge now (closes the previous one even if it is holding the ports)")
    args = parser.parse_args()

    if args.restart:
        return restart_bridge()

    system = {"win32": "windows", "darwin": "macos"}.get(sys.platform, "linux")
    actions = {
        "windows": (install_windows, uninstall_windows),
        "macos": (install_macos, uninstall_macos),
        "linux": (install_linux, uninstall_linux),
    }[system]

    if args.uninstall:
        actions[1](args.dry_run)
        print("✔ Auto-start removed.")
        return 0

    print("• Installing dependencies (websockets)…")
    if not args.dry_run:
        subprocess.run([sys.executable, "-m", "pip", "install", "-q", "-r", str(HERE / "requirements.txt")], check=True)
    ensure_config(args.dry_run)
    actions[0](args.dry_run)
    print("\n✔ Done. The bridge runs in the background and will start with your session.")
    print(f"  Logs: {LOG}")
    print("  Now open the extension popup: your servers should show up in green.")
    return 0

if __name__ == "__main__":
    sys.exit(main())

"""Single async entry point launching the full Project ViLulu live pipeline."""

from __future__ import annotations

import argparse
import asyncio
import os
import sys
from pathlib import Path

# Ensure project root is in sys.path
PROJECT_ROOT = Path(__file__).resolve().parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import uvicorn

from core.scripts import config
from core.engine.orchestrator import ViLuluOrchestrator
from core.telemetry.logger import get_logger
from frontend.web.server import create_web_app

_log = get_logger("main")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=config.APP_TITLE)
    parser.add_argument("--host", default=config.WEB_SERVER_HOST, help="Web server bind host")
    parser.add_argument("--port", type=int, default=config.WEB_SERVER_PORT, help="Web server bind port")
    parser.add_argument("--no-bridges", action="store_true", help="Disable external chat platform bridges")
    parser.add_argument("--no-ws", action="store_true", help="Disable VTS and OBS WebSocket background loops")
    parser.add_argument("--web-only", action="store_true", help="Hanya jalankan web dashboard, tanpa pipeline")
    parser.add_argument("--burst-test", type=int, default=0, help="Run N mock messages on startup for smoke testing")
    parser.add_argument("--mode", choices=["live_streaming", "content_recording"], default="live_streaming", help="live: stream dengan penonton. content_recording: rekam terarah tanpa penonton")
    return parser.parse_args()


async def _watch_ctrl_r(server: uvicorn.Server, restart_flag: list[bool]) -> None:
    """Listen for Ctrl+R (0x12) on Windows console to trigger instant restart."""
    if os.name != "nt":
        return
    import msvcrt

    while not server.should_exit:
        if msvcrt.kbhit():
            ch = msvcrt.getch()
            if ch == b"\x12":
                _log.info("Ctrl+R detected! Restarting ViLulu...")
                restart_flag[0] = True
                server.should_exit = True
                return
        await asyncio.sleep(0.15)


async def run_application(args: argparse.Namespace, restart_flag: list[bool]) -> None:
    """Boot orchestrator, FastAPI overlay/dashboard server, and optional startup burst."""
    orchestrator = ViLuluOrchestrator(
        persist_logs=True,
        enable_bridges=not args.no_bridges,
        enable_external_ws=not args.no_ws,
        mode="content_recording" if args.mode == "content_recording" else "live",
    )
    app = create_web_app(orchestrator, manage_lifecycle=not args.web_only)
    server_cfg = uvicorn.Config(
        app=app,
        host=args.host,
        port=args.port,
        log_level="info",
        access_log=False,
    )
    server = uvicorn.Server(server_cfg)

    _log.info("Dashboard URL: http://%s:%d/dashboard (Tekan Ctrl+R untuk Restart)", args.host, args.port)

    if args.burst_test > 0:
        async def _delayed_burst() -> None:
            await asyncio.sleep(2.0)
            bridge = orchestrator.get_mock_bridge()
            if bridge is not None:
                await bridge.emit_burst(args.burst_test, config.MOCK_STRESS_DEFAULT_RATE_PER_MINUTE)

        asyncio.create_task(_delayed_burst(), name="startup_burst")

    watcher = asyncio.create_task(_watch_ctrl_r(server, restart_flag), name="ctrl_r_watcher")
    try:
        await server.serve()
    finally:
        watcher.cancel()


def main() -> None:
    args = parse_args()
    restart_flag = [False]
    try:
        asyncio.run(run_application(args, restart_flag))
    except KeyboardInterrupt:
        _log.info("Shutting down ViLulu cleanly (Ctrl+C)")
    except Exception:
        _log.exception("Fatal error in ViLulu")
        os._exit(1)
    finally:
        # Exit code 42 signals run_vilulu.bat to restart immediately; 0 exits cleanly
        os._exit(42 if restart_flag[0] else 0)


if __name__ == "__main__":
    main()


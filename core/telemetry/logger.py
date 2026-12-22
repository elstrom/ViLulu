"""Structured logging, instant-flush .log file handler, and per-step latency timer."""

from __future__ import annotations

import json
import logging
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from core.scripts import config
_WIB_TZ = timezone(timedelta(hours=config.APP_HOST_TIMEZONE_OFFSET_HOURS))


class FlushFileHandler(logging.FileHandler):
    """FileHandler that flushes immediately after every emitted log line."""

    def emit(self, record: logging.LogRecord) -> None:
        super().emit(record)
        self.flush()


_SHARED_FILE_HANDLER: FlushFileHandler | None = None
_SHARED_CONSOLE_HANDLER: logging.StreamHandler | None = None
_LOG_TRUNCATED_ON_STARTUP: bool = False


def _ensure_handlers() -> tuple[FlushFileHandler, logging.StreamHandler]:
    global _SHARED_FILE_HANDLER, _SHARED_CONSOLE_HANDLER, _LOG_TRUNCATED_ON_STARTUP
    formatter = logging.Formatter(
        "[%(asctime)s] [%(levelname)s] [%(name)s] %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    if _SHARED_FILE_HANDLER is None:
        config.MAIN_LOG_FILE_PATH.parent.mkdir(parents=True, exist_ok=True)
        # Truncate log file on first initialization (mode="w" = write, replaces existing)
        if not _LOG_TRUNCATED_ON_STARTUP:
            _LOG_TRUNCATED_ON_STARTUP = True
            # Briefly open in write mode to truncate, then reopen in append for logging
            config.MAIN_LOG_FILE_PATH.write_text("", encoding="utf-8")
        _SHARED_FILE_HANDLER = FlushFileHandler(
            str(config.MAIN_LOG_FILE_PATH), mode="a", encoding="utf-8"
        )
        _SHARED_FILE_HANDLER.setFormatter(formatter)

    if _SHARED_CONSOLE_HANDLER is None:
        if sys.stdout is not None and hasattr(sys.stdout, "reconfigure"):
            try:
                sys.stdout.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass
        _SHARED_CONSOLE_HANDLER = logging.StreamHandler(sys.stdout)
        _SHARED_CONSOLE_HANDLER.setFormatter(formatter)

    return _SHARED_FILE_HANDLER, _SHARED_CONSOLE_HANDLER


def utc_now_iso() -> str:
    """Return an ISO-8601 timestamp in the configured host timezone."""
    return datetime.now(_WIB_TZ).isoformat()


def get_logger(name: str) -> logging.Logger:
    """Return a consistently formatted logger writing to both console and vilulu.log."""
    logger = logging.getLogger(f"{config.APP_NAME}.{name}")
    if not logger.handlers:
        file_h, console_h = _ensure_handlers()
        logger.addHandler(file_h)
        logger.addHandler(console_h)
        logger.setLevel(logging.INFO)
        logger.propagate = False
    return logger


class StepTimer:
    """Tracks per-step and cumulative millisecond timings and logs each step."""

    def __init__(self, logger: logging.Logger, label: str) -> None:
        self._logger = logger
        self._label = label
        self._start = time.perf_counter()
        self._last = self._start

    def step(self, step_name: str, message: str) -> float:
        now = time.perf_counter()
        step_ms = (now - self._last) * 1000.0
        total_ms = (now - self._start) * 1000.0
        self._last = now
        self._logger.info(
            "[STEP: %s] (+%.1fms | total %.1fms) [%s] %s",
            step_name,
            step_ms,
            total_ms,
            self._label,
            message,
        )
        return round(step_ms, 2)


def append_jsonl(path: Path, payload: dict[str, Any]) -> None:
    """Append one JSON object line to the target log file safely."""
    path.parent.mkdir(parents=True, exist_ok=True)
    record = {"timestamp": utc_now_iso(), **payload}
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(record, ensure_ascii=False) + "\n")

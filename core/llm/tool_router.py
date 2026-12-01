"""Asynchronous Tool Router separating non-blocking visual tools from data tools."""

from __future__ import annotations

import asyncio
import time
from collections.abc import Awaitable, Callable
from typing import Any

from core.scripts import config
from core.engine.events import ToolCallRequest, ToolExecutionResult
from core.telemetry.analytics import SessionAnalytics
from core.telemetry.logger import get_logger

_log = get_logger("llm.tool_router")
ToolHandler = Callable[[dict[str, Any]], Awaitable[dict[str, Any]]]


class AsyncToolRouter:
    """Routes native LFM3 function calls to registered handlers with parallel visual dispatch."""

    def __init__(self, analytics: SessionAnalytics) -> None:
        self._handlers: dict[str, ToolHandler] = {}
        self._analytics = analytics
        self._background_tasks: set[asyncio.Task[Any]] = set()

    def register(self, name: str, handler: ToolHandler) -> None:
        """Bind a tool name from TOOLS_SCHEMA to an async executor function."""
        self._handlers[name] = handler

    def is_visual_async(self, tool_name: str) -> bool:
        """Return True for non-blocking OBS/VTS visual tools."""
        return tool_name in config.VISUAL_ASYNC_TOOL_NAMES

    async def execute_one(self, req: ToolCallRequest) -> ToolExecutionResult:
        """Execute a single tool call and capture execution timing and product context."""
        t0 = time.perf_counter()
        handler = self._handlers.get(req.name)
        if handler is None:
            _log.warning("Unknown tool requested by LLM: %s", req.name)
            return ToolExecutionResult(
                call_id=req.call_id,
                name=req.name,
                ok=False,
                output={"error": f"Unknown tool: {req.name}"},
                duration_ms=round((time.perf_counter() - t0) * 1000.0, 2),
            )

        try:
            output = await handler(req.arguments)
            pid = req.arguments.get("product_id")
            self._analytics.record_tool_call(req.name, str(pid) if pid else None)
            return ToolExecutionResult(
                call_id=req.call_id,
                name=req.name,
                ok=True,
                output=output,
                duration_ms=round((time.perf_counter() - t0) * 1000.0, 2),
            )
        except Exception as exc:
            _log.error("Tool '%s' failed: %s", req.name, exc)
            return ToolExecutionResult(
                call_id=req.call_id,
                name=req.name,
                ok=False,
                output={"error": str(exc)},
                duration_ms=round((time.perf_counter() - t0) * 1000.0, 2),
            )

    def dispatch_visual_fire_and_forget(self, req: ToolCallRequest) -> None:
        """Launch OBS/VTS visual tool concurrently without stalling audio synthesis."""
        task = asyncio.create_task(self.execute_one(req), name=f"tool_{req.name}")
        self._background_tasks.add(task)
        task.add_done_callback(self._background_tasks.discard)

    async def execute_batch(
        self, calls: list[ToolCallRequest]
    ) -> list[ToolExecutionResult]:
        """Dispatch visual calls in background and await only data/external calls."""
        data_calls: list[ToolCallRequest] = []
        for req in calls:
            if self.is_visual_async(req.name):
                self.dispatch_visual_fire_and_forget(req)
            else:
                data_calls.append(req)

        if not data_calls:
            return []
        return list(await asyncio.gather(*(self.execute_one(c) for c in data_calls)))

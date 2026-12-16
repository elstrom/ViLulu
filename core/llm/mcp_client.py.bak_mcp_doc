"""Local MCP Bridge Client replacing remote Ollama HTTP connection."""

from __future__ import annotations

import asyncio
from typing import Any
from mcp import ClientSession
from mcp.client.sse import sse_client

from core.scripts import config
from core.telemetry.logger import get_logger

_log = get_logger("llm.mcp_client")


class LocalMCPBridgeClient:
    """Managing direct SSE connections to local Web MCP Bridge servers."""

    def __init__(self) -> None:
        self._active_sessions: dict[str, ClientSession] = {}
        self._contexts: list[Any] = []

    async def connect_all(self) -> None:
        """Membuka koneksi SSE ke seluruh server MCP lokal yang didaftarkan di config."""
        for server_name, sse_url in config.MCP_SERVERS.items():
            try:
                ctx = sse_client(sse_url)
                read_stream, write_stream = await ctx.__aenter__()
                session = ClientSession(read_stream, write_stream)
                await session.__aenter__()
                await session.initialize()

                self._contexts.append(ctx)
                self._active_sessions[server_name] = session
                _log.info("Terhubung ke MCP Server [%s] di %s", server_name, sse_url)
            except Exception as exc:
                _log.warning("Gagal terhubung ke MCP Server [%s]: %s", server_name, exc)

    async def get_all_tools(self) -> list[dict[str, Any]]:
        """Mengambil seluruh skema tool dari server MCP terhubung."""
        all_tools = []
        for server_name, session in self._active_sessions.items():
            res = await session.list_tools()
            for t in res.tools:
                all_tools.append({
                    "server": server_name,
                    "name": t.name,
                    "description": t.description,
                    "inputSchema": t.inputSchema,
                })
        return all_tools

    async def call_tool(self, server_name: str, tool_name: str, arguments: dict[str, Any]) -> Any:
        """Mengeksekusi tool langsung lewat protokol MCP lokal."""
        session = self._active_sessions.get(server_name)
        if not session:
            raise RuntimeError(f"Server MCP '{server_name}' tidak aktif atau belum terhubung.")

        _log.info("Executing MCP Tool -> [%s.%s]", server_name, tool_name)
        result = await session.call_tool(tool_name, arguments)
        return result.content

    async def aclose(self) -> None:
        """Menutup seluruh koneksi SSE MCP secara bersih."""
        for session in self._active_sessions.values():
            await session.__aexit__(None, None, None)
        for ctx in self._contexts:
            await ctx.__aexit__(None, None, None)
        self._active_sessions.clear()
        self._contexts.clear()

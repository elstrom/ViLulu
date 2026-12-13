"""Reverse-relay LLM client that routes ViLulu prompts to Web Gemini via Web MCP Bridge."""

from __future__ import annotations

import re
import time
from typing import Any, AsyncIterator

import httpx

from core.scripts import config
from core.llm.ollama_client import OllamaStreamEvent
from core.telemetry.logger import get_logger

_log = get_logger("core.llm.gemini_web")


class GeminiWebRelayClient:
    """Drop-in replacement for OllamaStreamingClient using Web MCP Bridge Reverse Relay."""

    def __init__(
        self,
        base_url: str | None = None,
        timeout_seconds: float | None = None,
        tab_target: str | None = None,
    ) -> None:
        self.base_url = (base_url or config.WMB_RELAY_BASE_URL).rstrip("/")
        self.timeout_seconds = float(timeout_seconds or config.WMB_RELAY_TIMEOUT_SECONDS)
        self.tab_target = (tab_target if tab_target is not None else config.WMB_RELAY_TAB_TARGET).strip()
        self.persona_interval: int = max(1, int(getattr(config, "WMB_RELAY_PERSONA_INTERVAL_TURNS", 5)))
        self._turn_count: int = 0
        self._last_system_block: str = ""
        self._client = httpx.AsyncClient(
            base_url=self.base_url,
            timeout=httpx.Timeout(connect=5.0, read=self.timeout_seconds + 10.0, write=10.0, pool=5.0),
        )

    async def check_health(self) -> tuple[bool, float, list[str]]:
        t0 = time.perf_counter()
        try:
            resp = await self._client.get("/relay/status", timeout=3.0)
            latency_ms = round((time.perf_counter() - t0) * 1000.0, 1)
            if resp.status_code == 200:
                data = resp.json()
                ready = bool(data.get("ready"))
                tabs = int(data.get("gemini_tabs") or 0)
                label = f"gemini-web (tabs={tabs})" if ready else "gemini-web (waiting tab/ext)"
                return True, latency_ms, [label]
            _log.warning("relay health: HTTP %s dari %s/relay/status", resp.status_code, self.base_url)
            return False, latency_ms, []
        except Exception as exc:
            latency_ms = round((time.perf_counter() - t0) * 1000.0, 1)
            _log.warning("relay health gagal: %s -> %s/relay/status (%s)", type(exc).__name__, self.base_url, exc)
            return False, latency_ms, []

    async def prewarm(self) -> float:
        t0 = time.perf_counter()
        await self.check_health()
        return round((time.perf_counter() - t0) * 1000.0, 1)

    def _compose_prompt(self, messages: list[dict[str, Any]]) -> str:
        system_parts: list[str] = []
        last_user = ""
        for msg in messages:
            role = str(msg.get("role") or "").lower()
            content = str(msg.get("content") or "").strip()
            if not content:
                continue
            if role == "system":
                system_parts.append(content)
            elif role == "user":
                last_user = content

        system_block = "\n\n".join(system_parts)
        should_inject = (
            bool(system_block)
            and (
                self._turn_count == 0
                or (self._turn_count % self.persona_interval == 0)
                or system_block != self._last_system_block
            )
        )
        self._turn_count += 1
        if should_inject:
            self._last_system_block = system_block
            return (
                f"[VILULU PERSONA INSTRUCTIONS - FOLLOW THROUGHOUT THIS SESSION]\n{system_block}\n\n"
                f"---\n{last_user}"
            ).strip()
        return last_user

    def _build_relay_payload(self, prompt: str) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "prompt": prompt,
            "target": "gemini",
            "timeout": self.timeout_seconds,
            "wait_complete": True,
        }
        if self.tab_target:
            if self.tab_target.isdigit():
                payload["tab_id"] = int(self.tab_target)
            else:
                payload["tab_url"] = self.tab_target
        return payload

    async def stream_chat(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
    ) -> AsyncIterator[OllamaStreamEvent]:
        del tools
        prompt = self._compose_prompt(messages)
        if not prompt:
            return

        payload = self._build_relay_payload(prompt)
        _log.info("relay chat: kirim %d karakter ke %s/relay/chat", len(prompt), self.base_url)
        try:
            resp = await self._client.post("/relay/chat", json=payload)
        except Exception as exc:
            _log.error("relay chat gagal konek: %s -> %s (%s)", type(exc).__name__, self.base_url, exc)
            raise
        try:
            data = resp.json()
        except Exception:
            data = {}
        if resp.status_code != 200 or not data.get("ok"):
            err = data.get("error") or f"HTTP {resp.status_code}"
            _log.error("relay chat ditolak (%s): %s", resp.status_code, str(data)[:300])
            raise RuntimeError(f"Gemini Web relay error: {err}")
        _log.info("relay chat: balasan %d karakter diterima", len(str(data.get('text') or '')))

        full_text = str(data.get("text") or "").replace("[END_OF_REPLY]", "").strip()
        if not full_text:
            return
        if full_text.endswith((",", ";", ":")):
            _log.warning("Gemini Web relay returned potentially truncated text: %r", full_text)

        chunks = re.split(r"(?<=[.!?\n])\s+", full_text)
        for idx, chunk in enumerate(chunks):
            piece = chunk if idx == 0 else " " + chunk
            if piece:
                yield OllamaStreamEvent(kind="token", text=piece)

    async def aclose(self) -> None:
        await self._client.aclose()
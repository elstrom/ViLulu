"""Persistent HTTP/2 streaming client for Ollama LFM3 inference at eta.lulabid.com."""

from __future__ import annotations

import json
import time
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from typing import Any

import httpx

from core.scripts import config
from core.engine.events import ToolCallRequest
from core.telemetry.logger import get_logger

_log = get_logger("llm.ollama_client")


@dataclass(slots=True)
class OllamaStreamEvent:
    """Single parsed streaming event emitted by Ollama /api/chat."""

    kind: str
    text: str = ""
    tool_calls: list[ToolCallRequest] = field(default_factory=list)
    done: bool = False


class OllamaStreamingClient:
    """HTTP/2 pooled streaming client keeping LFM3 warm in remote VRAM."""

    def __init__(self) -> None:
        limits = httpx.Limits(
            max_connections=config.OLLAMA_MAX_CONNECTIONS,
            max_keepalive_connections=config.OLLAMA_MAX_KEEPALIVE_CONNECTIONS,
        )
        timeout = httpx.Timeout(
            connect=config.OLLAMA_CONNECT_TIMEOUT_SECONDS,
            read=config.OLLAMA_READ_TIMEOUT_SECONDS,
            write=config.OLLAMA_CONNECT_TIMEOUT_SECONDS,
            pool=config.OLLAMA_CONNECT_TIMEOUT_SECONDS,
        )
        self._client = httpx.AsyncClient(
            base_url=config.OLLAMA_BASE_URL,
            http2=config.OLLAMA_USE_HTTP2,
            limits=limits,
            timeout=timeout,
        )
        self._active_model: str = config.OLLAMA_MODEL_NAME
        self._supports_tools: bool = True
        self._supports_think: bool = True

    async def aclose(self) -> None:
        """Close underlying HTTP/2 connection pool cleanly."""
        await self._client.aclose()

    async def check_health(self) -> tuple[bool, float, list[str]]:
        """Ping Ollama /api/tags and return (ok, latency_ms, model_names)."""
        t0 = time.perf_counter()
        try:
            resp = await self._client.get(config.OLLAMA_TAGS_ENDPOINT)
            resp.raise_for_status()
            latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
            models = [m.get("name", "") for m in resp.json().get("models", [])]
            return True, latency_ms, models
        except (httpx.HTTPError, ValueError) as exc:
            latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
            _log.warning("Ollama health check failed: %s", exc)
            return False, latency_ms, []

    async def resolve_active_model(self) -> str:
        """Pick configured model if available on Ollama, otherwise fall back without blocking."""
        ok, _, models = await self.check_health()
        target = config.OLLAMA_MODEL_NAME
        target_base = target.split(":")[0].lower()
        if ok and models:
            matched = next((m for m in models if m.lower() == target.lower()), None)
            if matched is None:
                matched = next((m for m in models if m.lower().startswith(f"{target_base}:")), None)
            if matched is not None:
                self._active_model = matched
            else:
                self._active_model = config.OLLAMA_FALLBACK_MODEL_NAME
                _log.info(
                    "Model '%s' belum tersedia di %s, sementara memakai '%s'",
                    config.OLLAMA_MODEL_NAME,
                    config.OLLAMA_BASE_URL,
                    self._active_model,
                )
        else:
            self._active_model = config.OLLAMA_FALLBACK_MODEL_NAME

        low = self._active_model.lower()
        self._supports_think = ("lfm" in low) or ("qwen3" in low)
        self._supports_tools = "gemma2" not in low
        return self._active_model

    async def prewarm(self) -> float:
        """Load and pin the resolved Ollama model and static prefix in remote VRAM."""
        await self.resolve_active_model()
        t0 = time.perf_counter()
        payload: dict[str, Any] = {
            "model": self._active_model,
            "messages": [
                {"role": "system", "content": config.PERSONA_LULU_SYSTEM_PROMPT},
                {"role": "user", "content": config.OLLAMA_PREWARM_PROMPT},
            ],
            "stream": False,
            "keep_alive": config.OLLAMA_KEEP_ALIVE,
            "options": {
                "temperature": config.OLLAMA_TEMPERATURE,
                "top_p": config.OLLAMA_TOP_P,
                "num_ctx": config.OLLAMA_NUM_CTX,
                "num_predict": 8,
            },
        }
        if self._supports_tools and config.TOOLS_SCHEMA:
            payload["tools"] = config.TOOLS_SCHEMA
        if self._supports_think:
            payload["think"] = config.OLLAMA_ENABLE_THINKING

        try:
            resp = await self._client.post(config.OLLAMA_CHAT_ENDPOINT, json=payload)
            if resp.status_code == 400 and ("tools" in payload or "think" in payload):
                payload.pop("tools", None)
                payload.pop("think", None)
                self._supports_tools = False
                self._supports_think = False
                resp = await self._client.post(config.OLLAMA_CHAT_ENDPOINT, json=payload)
            resp.raise_for_status()
        except (httpx.HTTPError, TimeoutError) as exc:
            if self._active_model != config.OLLAMA_FALLBACK_MODEL_NAME:
                _log.warning(
                    "Prewarm '%s' gagal/timeout (%s), sementara fallback ke '%s'",
                    self._active_model,
                    exc,
                    config.OLLAMA_FALLBACK_MODEL_NAME,
                )
                self._active_model = config.OLLAMA_FALLBACK_MODEL_NAME
                self._supports_think = True
                self._supports_tools = True
                payload["model"] = self._active_model
                if config.TOOLS_SCHEMA:
                    payload["tools"] = config.TOOLS_SCHEMA
                payload["think"] = config.OLLAMA_ENABLE_THINKING
                resp = await self._client.post(config.OLLAMA_CHAT_ENDPOINT, json=payload)
                resp.raise_for_status()
            else:
                raise
        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        _log.info("Prewarmed %s at %s in %.1f ms", self._active_model, config.OLLAMA_BASE_URL, elapsed_ms)
        return elapsed_ms

    async def stream_chat(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
    ) -> AsyncIterator[OllamaStreamEvent]:
        """Stream token deltas and native tool_calls from Ollama /api/chat."""
        payload: dict[str, Any] = {
            "model": self._active_model,
            "messages": messages,
            "stream": True,
            "keep_alive": config.OLLAMA_KEEP_ALIVE,
            "options": {
                "temperature": config.OLLAMA_TEMPERATURE,
                "top_p": config.OLLAMA_TOP_P,
                "num_ctx": config.OLLAMA_NUM_CTX,
                "num_predict": config.OLLAMA_NUM_PREDICT,
            },
        }
        if self._supports_think:
            payload["think"] = config.OLLAMA_ENABLE_THINKING
        if tools and self._supports_tools:
            payload["tools"] = tools

        async with self._client.stream("POST", config.OLLAMA_CHAT_ENDPOINT, json=payload) as resp:
            resp.raise_for_status()
            async for raw_line in resp.aiter_lines():
                if not raw_line:
                    continue
                chunk = json.loads(raw_line)
                msg = chunk.get("message", {})
                token_text = msg.get("content", "")
                if token_text:
                    yield OllamaStreamEvent(kind="token", text=token_text)

                raw_calls = msg.get("tool_calls") or []
                if raw_calls:
                    parsed_calls: list[ToolCallRequest] = []
                    for idx, tc in enumerate(raw_calls):
                        fn = tc.get("function", {})
                        args = fn.get("arguments") or {}
                        if isinstance(args, str):
                            args = json.loads(args)
                        parsed_calls.append(
                            ToolCallRequest(
                                call_id=str(tc.get("id") or f"call_{idx}"),
                                name=str(fn.get("name", "")),
                                arguments=dict(args),
                            )
                        )
                    yield OllamaStreamEvent(kind="tool_call", tool_calls=parsed_calls)

                if chunk.get("done"):
                    yield OllamaStreamEvent(kind="done", done=True)
                    break

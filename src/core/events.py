"""Unified domain event and task schemas across the ViLulu pipeline."""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any


@dataclass(slots=True)
class ChatEvent:
    """Normalized pure-text incoming event from TikTok, YouTube, Twitch, or Mock."""

    event_id: str
    platform: str
    user_id: str
    username: str
    text: str
    event_type: str
    received_at: float = field(default_factory=time.monotonic)


@dataclass(slots=True)
class QueuedTask:
    """Prioritized and optionally deduplicated work item consumed by Orchestrator."""

    task_id: str
    priority: int
    usernames: list[str]
    combined_text: str
    event_type: str
    platform: str
    created_at: float
    expires_at: float
    merged_count: int = 1
    whisper_instruction: str = ""
    source: str = "chat"

    def is_expired(self, now: float) -> bool:
        """Return True when this queued item exceeded its configured TTL."""
        return now > self.expires_at


@dataclass(slots=True)
class ToolCallRequest:
    """Normalized tool invocation emitted by LFM3 native function calling."""

    call_id: str
    name: str
    arguments: dict[str, Any]


@dataclass(slots=True)
class ToolExecutionResult:
    """Result returned by executing either a data tool or a visual async tool."""

    call_id: str
    name: str
    ok: bool
    output: dict[str, Any]
    duration_ms: float

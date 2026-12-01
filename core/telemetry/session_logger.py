"""Per-session JSON conversation logger, decision audit, and TikTok raw event archive."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from core.scripts import config
from core.telemetry.logger import append_jsonl, get_logger, utc_now_iso

_log = get_logger("telemetry.session_logger")
_WIB_TZ = timezone(timedelta(hours=config.APP_HOST_TIMEZONE_OFFSET_HOURS))


class SessionFileLogger:
    """Creates per-session JSON logs for conversations, chat decisions, and TikTok events."""

    def __init__(self, enabled: bool = True) -> None:
        self._enabled = enabled
        self.session_id = datetime.now(_WIB_TZ).strftime("session_%Y%m%d_%H%M%S")
        self.session_dir: Path = config.SESSIONS_LOG_DIR / self.session_id
        self.conversation_json_path: Path = self.session_dir / "conversation.json"
        self.decisions_jsonl_path: Path = self.session_dir / "decisions.jsonl"
        self.tiktok_events_jsonl_path: Path = self.session_dir / "tiktok_events.jsonl"
        self._conversations: list[dict[str, Any]] = []
        if self._enabled:
            self.session_dir.mkdir(parents=True, exist_ok=True)
            self._flush_conversation_json()
            _log.info("Session logs directory initialized: %s", self.session_dir)

    def _flush_conversation_json(self) -> None:
        if not self._enabled:
            return
        payload = {
            "session_id": self.session_id,
            "updated_at": utc_now_iso(),
            "total_turns": len(self._conversations),
            "turns": self._conversations,
        }
        self.conversation_json_path.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    def log_conversation_turn(
        self,
        task_id: str,
        priority: int,
        usernames: list[str],
        user_text: str,
        lulu_reply: str,
        product_ids: list[str],
        telemetry: dict[str, Any],
    ) -> None:
        """Record one chat-to-Lulu reply pair into per-session conversation.json."""
        if not self._enabled:
            return
        self._conversations.append(
            {
                "timestamp": utc_now_iso(),
                "task_id": task_id,
                "priority": priority,
                "usernames": usernames,
                "chat_text": user_text,
                "lulu_reply": lulu_reply,
                "product_ids": product_ids,
                "latency": telemetry,
            }
        )
        self._flush_conversation_json()

    def log_decision(
        self,
        decision: str,
        reason: str,
        platform: str,
        username: str,
        text: str,
        priority: int | None = None,
    ) -> None:
        """Record automatic ANSWERED vs IGNORED decision for every incoming event."""
        if not self._enabled:
            return
        append_jsonl(
            self.decisions_jsonl_path,
            {
                "decision": decision,
                "reason": reason,
                "platform": platform,
                "username": username,
                "priority": priority,
                "text": text,
            },
        )

    def log_tiktok_event(self, event_payload: dict[str, Any]) -> None:
        """Persist raw incoming TikTok Live chat/gift/follow/share/like event."""
        if not self._enabled:
            return
        append_jsonl(self.tiktok_events_jsonl_path, event_payload)

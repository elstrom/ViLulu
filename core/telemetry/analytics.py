"""Operational KPI, chat engagement, and product conversion analytics."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from typing import Any

from core.scripts import config
from .logger import append_jsonl, get_logger, utc_now_iso

_log = get_logger("telemetry.analytics")


@dataclass
class SessionAnalytics:
    """In-memory counters and recent logs for Operator Dashboard & post-live curation."""

    persist_logs: bool
    started_at: str = field(default_factory=utc_now_iso)
    chats_received: int = 0
    chats_accepted: int = 0
    chats_blocked: int = 0
    chats_deduplicated: int = 0
    chats_expired: int = 0
    chats_cooldown_dropped: int = 0
    turns_answered_p1: int = 0
    turns_answered_p2: int = 0
    turns_answered_p3_idle: int = 0
    faq_cache_hits: int = 0
    audio_bridge_hits: int = 0
    output_guard_blocks: int = 0
    tool_calls_count: Counter[str] = field(default_factory=Counter)
    product_mentions: Counter[str] = field(default_factory=Counter)
    product_pins: list[dict[str, Any]] = field(default_factory=list)
    recent_interactions: list[dict[str, Any]] = field(default_factory=list)
    recent_chats: list[dict[str, Any]] = field(default_factory=list)
    recent_audit: list[dict[str, Any]] = field(default_factory=list)

    def record_incoming(self) -> None:
        self.chats_received += 1

    def record_incoming_chat(self, username: str, text: str) -> None:
        self.recent_chats.append({
            "timestamp": utc_now_iso(),
            "username": username,
            "text": text,
        })
        self.recent_chats = self.recent_chats[-config.WEB_RECENT_CHAT_LOG_LIMIT :]

    def record_accepted(self) -> None:
        self.chats_accepted += 1

    def record_blocked(self, reason: str, username: str, text: str) -> None:
        self.chats_blocked += 1
        entry = {
            "kind": "input_blocked",
            "reason": reason,
            "username": username,
            "text": text,
            "timestamp": utc_now_iso(),
        }
        self.recent_audit.append(entry)
        self.recent_audit = self.recent_audit[-config.WEB_RECENT_AUDIT_LOG_LIMIT :]
        if self.persist_logs:
            try:
                append_jsonl(config.AUDIT_LOG_FILE_PATH, entry)
            except OSError as exc:
                _log.warning("Failed writing audit JSONL: %s", exc)

    def record_output_guard_block(self, reason: str, original_text: str) -> None:
        self.output_guard_blocks += 1
        entry = {
            "kind": "output_blocked",
            "reason": reason,
            "username": config.PERSONA_NAME,
            "text": original_text,
            "timestamp": utc_now_iso(),
        }
        self.recent_audit.append(entry)
        self.recent_audit = self.recent_audit[-config.WEB_RECENT_AUDIT_LOG_LIMIT :]
        if self.persist_logs:
            try:
                append_jsonl(config.AUDIT_LOG_FILE_PATH, entry)
            except OSError as exc:
                _log.warning("Failed writing output guard audit JSONL: %s", exc)

    def record_deduplicated(self) -> None:
        self.chats_deduplicated += 1

    def record_expired(self) -> None:
        self.chats_expired += 1

    def record_cooldown_drop(self) -> None:
        self.chats_cooldown_dropped += 1

    def record_turn_completed(
        self,
        priority: int,
        usernames: list[str],
        user_text: str,
        assistant_text: str,
        matched_product_ids: list[str],
        ttfa_ms: float | None,
    ) -> None:
        if priority == config.PRIORITY_BUY_INTENT:
            self.turns_answered_p1 += 1
        elif priority == config.PRIORITY_ENGAGEMENT:
            self.turns_answered_p2 += 1
        else:
            self.turns_answered_p3_idle += 1

        for pid in matched_product_ids:
            self.product_mentions[pid] += 1

        item = {
            "timestamp": utc_now_iso(),
            "priority": priority,
            "usernames": usernames,
            "user_text": user_text,
            "assistant_text": assistant_text,
            "product_ids": matched_product_ids,
            "ttfa_ms": ttfa_ms,
        }
        self.recent_interactions.append(item)
        self.recent_interactions = self.recent_interactions[-config.WEB_RECENT_CHAT_LOG_LIMIT :]
        if self.persist_logs:
            try:
                append_jsonl(config.SESSION_LOG_FILE_PATH, item)
            except OSError as exc:
                _log.warning("Failed writing interaction JSONL: %s", exc)

    def record_tool_call(self, tool_name: str, product_id: str | None = None) -> None:
        self.tool_calls_count[tool_name] += 1
        if tool_name == "pin_product_banner" and product_id:
            self.product_pins.append({"timestamp": utc_now_iso(), "product_id": product_id})
            self.product_pins = self.product_pins[-config.WEB_RECENT_CHAT_LOG_LIMIT :]

    def snapshot(self) -> dict[str, Any]:
        """Return a JSON-serializable summary for the Operator Dashboard."""
        return {
            "started_at": self.started_at,
            "chats_received": self.chats_received,
            "chats_accepted": self.chats_accepted,
            "chats_blocked": self.chats_blocked,
            "chats_deduplicated": self.chats_deduplicated,
            "chats_expired": self.chats_expired,
            "chats_cooldown_dropped": self.chats_cooldown_dropped,
            "turns_answered_p1": self.turns_answered_p1,
            "turns_answered_p2": self.turns_answered_p2,
            "turns_answered_p3_idle": self.turns_answered_p3_idle,
            "faq_cache_hits": self.faq_cache_hits,
            "audio_bridge_hits": self.audio_bridge_hits,
            "output_guard_blocks": self.output_guard_blocks,
            "tool_calls": dict(self.tool_calls_count),
            "top_products": self.product_mentions.most_common(5),
            "recent_pins": self.product_pins[-10:],
            "recent_chats": self.recent_chats[-15:],
            "recent_interactions": self.recent_interactions[-15:],
            "recent_audit": self.recent_audit[-15:],
        }

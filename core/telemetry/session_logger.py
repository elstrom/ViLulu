"""Per-session JSON conversation logger, decision audit, and TikTok raw event archive."""

from __future__ import annotations

import json
import re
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

    def read_session_chat(
        self,
        query: str = "tail 10",
        fallback_memory: Any | None = None,
        max_chars: int = 8000,
    ) -> str:
        """Read and format Q&A history from active session conversation.json (or SessionMemory fallback)."""
        turns: list[dict[str, Any]] = []
        if self._enabled and self.conversation_json_path.exists():
            try:
                raw = json.loads(self.conversation_json_path.read_text(encoding="utf-8"))
                if isinstance(raw, dict) and isinstance(raw.get("turns"), list):
                    turns = raw["turns"]
            except Exception as err:
                _log.warning("Failed reading conversation.json: %s", err)

        if not turns and self._conversations:
            turns = list(self._conversations)

        if not turns and fallback_memory is not None:
            mem_msgs = getattr(fallback_memory, "_turns", None)
            if mem_msgs:
                msg_list = list(mem_msgs)
                for i in range(0, len(msg_list), 2):
                    u_msg = msg_list[i].get("content", "") if i < len(msg_list) else ""
                    a_msg = msg_list[i + 1].get("content", "") if i + 1 < len(msg_list) else ""
                    turns.append({
                        "usernames": ["Viewer"],
                        "chat_text": u_msg,
                        "lulu_reply": a_msg,
                    })

        if not turns:
            return "Belum ada riwayat percakapan pada sesi ini."

        indexed_turns = list(enumerate(turns, start=1))
        q = (query or "").strip()
        q_lower = q.lower()

        tail_match = re.fullmatch(r"tail(?:\s+(\d+))?", q_lower)
        head_match = re.fullmatch(r"head(?:\s+(\d+))?", q_lower)

        if not q_lower or tail_match:
            n = int(tail_match.group(1)) if (tail_match and tail_match.group(1)) else 10
            n = max(1, n)
            selected = indexed_turns[-n:]
        elif head_match:
            n = int(head_match.group(1)) if head_match.group(1) else 10
            n = max(1, n)
            selected = indexed_turns[:n]
        elif q_lower == "all":
            selected = indexed_turns
        else:
            keywords = [w for w in re.split(r"\s+", q_lower) if w]
            matched = []
            for idx, t in indexed_turns:
                haystack = " ".join([
                    " ".join(t.get("usernames") or []),
                    str(t.get("chat_text") or ""),
                    str(t.get("lulu_reply") or ""),
                ]).lower()
                if any(kw in haystack for kw in keywords):
                    matched.append((idx, t))
            selected = matched[-10:] if matched else []

        if not selected:
            return f"Tidak ditemukan riwayat percakapan untuk query '{q}'."

        lines: list[str] = []
        used_chars = 0
        for idx, t in selected:
            users = ", ".join(t.get("usernames") or ["Viewer"])
            user_q = str(t.get("chat_text") or "").strip()
            lulu_a = str(t.get("lulu_reply") or "").strip()
            block = f"Turn #{idx} | Penonton ({users}): {user_q}\nLulu: {lulu_a}"
            if used_chars + len(block) > max_chars and lines:
                lines.append("... (dipotong karena batas ukuran konteks)")
                break
            lines.append(block)
            used_chars += len(block) + 2

        return "\n\n".join(lines)

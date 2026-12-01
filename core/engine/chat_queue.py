"""Smart 3-tier priority chat queue with deduplication, TTL expiry, and user cooldown."""

from __future__ import annotations

import asyncio
import heapq
import re
import time
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from typing import Any

from core.scripts import config
from .events import ChatEvent, QueuedTask
from core.telemetry.logger import get_logger

_log = get_logger("core.chat_queue")
_NON_WORD_RE = re.compile(r"[^a-z0-9\s]+")


def normalize_for_similarity(text: str) -> str:
    """Normalize text for deterministic duplicate question clustering."""
    lowered = text.lower().strip()
    cleaned = _NON_WORD_RE.sub(" ", lowered)
    return " ".join(cleaned.split())


def classify_priority(event: ChatEvent) -> int:
    """Assign P1 (buy intent), P2 (engagement/chat), or P3 (idle)."""
    lowered = event.text.lower()
    if any(kw in lowered for kw in config.BUY_INTENT_KEYWORDS):
        return config.PRIORITY_BUY_INTENT
    if event.event_type in config.ENGAGEMENT_EVENT_TYPES:
        return config.PRIORITY_ENGAGEMENT
    return config.PRIORITY_ENGAGEMENT


@dataclass(order=True)
class _HeapEntry:
    priority: int
    sequence: int
    task_id: str = field(compare=False)


class ChatPriorityQueue:
    """Thread/async-safe priority queue enforcing cooldown, dedup window, and TTL."""

    def __init__(self) -> None:
        self._heap: list[_HeapEntry] = []
        self._tasks: dict[str, QueuedTask] = {}
        self._norm_texts: dict[str, str] = {}
        self._user_last_seen: dict[str, float] = {}
        self._sequence: int = 0
        self._task_counter: int = 0
        self._not_empty = asyncio.Event()

    def __len__(self) -> int:
        return len(self._tasks)

    def _next_task_id(self) -> str:
        self._task_counter += 1
        return f"task-{self._task_counter:06d}"

    def _prune_expired(self, now: float) -> int:
        expired_ids = [tid for tid, task in self._tasks.items() if task.is_expired(now)]
        for tid in expired_ids:
            self._tasks.pop(tid, None)
            self._norm_texts.pop(tid, None)
        if not self._tasks:
            self._not_empty.clear()
        return len(expired_ids)

    def enqueue(self, event: ChatEvent, bypass_cooldown: bool = False) -> tuple[str, QueuedTask | None, int]:
        """Insert a validated ChatEvent into the queue.

        Returns (status, task_or_none, expired_count) where status is one of:
        'enqueued', 'deduplicated', 'cooldown_dropped', 'full_dropped'.
        """
        now = time.monotonic()
        expired_count = self._prune_expired(now)

        if not bypass_cooldown:
            last_seen = self._user_last_seen.get(event.user_id)
            if last_seen is not None and (now - last_seen) < config.CHAT_USER_COOLDOWN_SECONDS:
                return "cooldown_dropped", None, expired_count
            self._user_last_seen[event.user_id] = now

        priority = classify_priority(event)
        norm_text = normalize_for_similarity(event.text)

        # Aggregate similar recent questions inside the deduplication time window
        for tid, existing in self._tasks.items():
            if existing.priority != priority:
                continue
            if (now - existing.created_at) > config.CHAT_DEDUP_WINDOW_SECONDS:
                continue
            existing_norm = self._norm_texts.get(tid, "")
            ratio = SequenceMatcher(None, norm_text, existing_norm).ratio()
            if ratio >= config.CHAT_DEDUP_SIMILARITY_THRESHOLD:
                if event.username not in existing.usernames:
                    existing.usernames.append(event.username)
                existing.merged_count += 1
                existing.expires_at = max(existing.expires_at, now + config.CHAT_MESSAGE_TTL_SECONDS)
                return "deduplicated", existing, expired_count

        if len(self._tasks) >= config.CHAT_QUEUE_MAX_SIZE:
            # Drop lowest-priority oldest task if incoming is higher priority (P1)
            if priority == config.PRIORITY_BUY_INTENT:
                evict_id = next(
                    (tid for tid, t in self._tasks.items() if t.priority > config.PRIORITY_BUY_INTENT),
                    None,
                )
                if evict_id is not None:
                    self._tasks.pop(evict_id, None)
                    self._norm_texts.pop(evict_id, None)
                else:
                    return "full_dropped", None, expired_count
            else:
                return "full_dropped", None, expired_count

        task_id = self._next_task_id()
        task = QueuedTask(
            task_id=task_id,
            priority=priority,
            usernames=[event.username],
            combined_text=event.text.strip(),
            event_type=event.event_type,
            platform=event.platform,
            created_at=now,
            expires_at=now + config.CHAT_MESSAGE_TTL_SECONDS,
            merged_count=1,
            source="chat",
        )
        self._sequence += 1
        self._tasks[task_id] = task
        self._norm_texts[task_id] = norm_text
        heapq.heappush(self._heap, _HeapEntry(priority=priority, sequence=self._sequence, task_id=task_id))
        self._not_empty.set()
        return "enqueued", task, expired_count

    def enqueue_system_task(self, priority: int, text: str, source: str, whisper: str = "") -> QueuedTask:
        """Enqueue a deterministic idle pitch or operator whisper task."""
        now = time.monotonic()
        task_id = self._next_task_id()
        task = QueuedTask(
            task_id=task_id,
            priority=priority,
            usernames=[config.PERSONA_NAME],
            combined_text=text.strip(),
            event_type="system",
            platform="internal",
            created_at=now,
            expires_at=now + config.CHAT_MESSAGE_TTL_SECONDS,
            merged_count=1,
            whisper_instruction=whisper,
            source=source,
        )
        self._sequence += 1
        self._tasks[task_id] = task
        self._norm_texts[task_id] = normalize_for_similarity(text)
        heapq.heappush(self._heap, _HeapEntry(priority=priority, sequence=self._sequence, task_id=task_id))
        self._not_empty.set()
        return task

    def pop_ready(self) -> tuple[QueuedTask | None, int]:
        """Pop the highest-priority unexpired task immediately, or None."""
        now = time.monotonic()
        expired_count = self._prune_expired(now)
        while self._heap:
            entry = heapq.heappop(self._heap)
            task = self._tasks.pop(entry.task_id, None)
            self._norm_texts.pop(entry.task_id, None)
            if task is None:
                continue
            if task.is_expired(now):
                expired_count += 1
                continue
            if not self._tasks:
                self._not_empty.clear()
            return task, expired_count
        self._not_empty.clear()
        return None, expired_count

    async def wait_for_item(self, timeout_seconds: float) -> bool:
        """Wait until at least one item is in the queue or timeout elapses."""
        if self._tasks:
            return True
        try:
            await asyncio.wait_for(self._not_empty.wait(), timeout=timeout_seconds)
            return True
        except asyncio.TimeoutError:
            return False

    def clear(self) -> int:
        """Remove all pending items from the queue (Operator emergency clear)."""
        count = len(self._tasks)
        self._heap.clear()
        self._tasks.clear()
        self._norm_texts.clear()
        self._not_empty.clear()
        _log.info("Cleared %d queued chat tasks", count)
        return count

    def snapshot(self) -> list[dict[str, Any]]:
        """Return ordered preview of queued tasks for the Operator Dashboard."""
        now = time.monotonic()
        self._prune_expired(now)
        ordered = sorted(self._tasks.values(), key=lambda t: (t.priority, t.created_at))
        return [
            {
                "task_id": t.task_id,
                "priority": t.priority,
                "usernames": t.usernames,
                "text": t.combined_text,
                "merged_count": t.merged_count,
                "platform": t.platform,
                "source": t.source,
                "ttl_remaining_s": round(max(0.0, t.expires_at - now), 1),
            }
            for t in ordered[:25]
        ]

'''Antrean chat tunggal di tabel pending_queue (admin.db).

Interface sama dengan ChatPriorityQueue versi RAM: enqueue, enqueue_system_task,
pop_ready, wait_for_item, mark_done, clear, snapshot, dan len().
Aturan dedup, cooldown, TTL, dan batas total CHAT_QUEUE_MAX_SIZE tetap di kode ini.
Datanya saja yang disimpan di SQL.
'''

from __future__ import annotations

import asyncio
import json
import sqlite3
import threading
import time
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any

from core.engine.chat_queue import classify_priority, normalize_for_similarity
from core.engine.events import ChatEvent, QueuedTask
from core.scripts import config
from core.telemetry.logger import get_logger

_log = get_logger('core.chat_store')

_PENDING = 'pending'
_PROCESSING = 'processing'
_ANSWERED = 'answered'
_SKIPPED = 'skipped'

_EXTRA_COLUMNS = {
    'user_id': 'TEXT',
    'created_ts': 'REAL',
}


def _mono_from_wall(wall: float) -> float:
    return time.monotonic() - (time.time() - wall)


def _task_id(rid: int) -> str:
    return 'task-' + format(rid, '06d')


def _to_task(r: sqlite3.Row) -> QueuedTask:
    return QueuedTask(
        task_id=_task_id(int(r['id'])),
        priority=int(r['priority']),
        usernames=json.loads(r['usernames'] or '[]'),
        combined_text=r['combined_text'] or '',
        event_type=r['event_type'] or '',
        platform=r['platform'] or '',
        created_at=_mono_from_wall(float(r['created_ts'] or 0.0)),
        expires_at=_mono_from_wall(float(r['expires_at'] or 0.0)),
        merged_count=int(r['merged_count'] or 1),
        whisper_instruction=r['whisper'] or '',
        source=r['source'] or 'chat',
    )


class ChatPriorityQueue:
    '''Antrean chat di SQLite. Satu sumber data, aman dipakai dari beberapa thread.'''

    def __init__(self, db_path: str | Path | None = None) -> None:
        self._path = str(db_path or config.ADMIN_DB_PATH)
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(self._path, isolation_level=None, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._ensure_schema()

    def _ensure_schema(self) -> None:
        with self._lock:
            cols = {r[1] for r in self._conn.execute('PRAGMA table_info(pending_queue)')}
            for name, decl in _EXTRA_COLUMNS.items():
                if name not in cols:
                    self._conn.execute('ALTER TABLE pending_queue ADD COLUMN ' + name + ' ' + decl)
            self._conn.execute('CREATE INDEX IF NOT EXISTS idx_pq_status_prio ON pending_queue (status, priority, id)')
            self._conn.execute('CREATE INDEX IF NOT EXISTS idx_pq_user ON pending_queue (user_id, created_ts)')
            stale = self._conn.execute(
                'UPDATE pending_queue SET status = ? WHERE status = ?', (_SKIPPED, _PROCESSING)
            ).rowcount
            if stale:
                _log.info('Recovered %d stale processing chat tasks on startup', stale)

    def _insert(self, row: dict[str, Any]) -> int:
        cols = ', '.join(row.keys())
        marks = ', '.join('?' for _ in row)
        cur = self._conn.execute('INSERT INTO pending_queue (' + cols + ') VALUES (' + marks + ')', tuple(row.values()))
        return int(cur.lastrowid)

    def _expire(self, now: float) -> int:
        cur = self._conn.execute(
            'UPDATE pending_queue SET status = ? WHERE status = ? AND expires_at < ?',
            (_SKIPPED, _PENDING, now),
        )
        return cur.rowcount

    def _count_pending(self) -> int:
        return int(self._conn.execute('SELECT COUNT(*) FROM pending_queue WHERE status = ?', (_PENDING,)).fetchone()[0])

    def _task_by_id(self, rid: int) -> QueuedTask | None:
        r = self._conn.execute('SELECT * FROM pending_queue WHERE id = ?', (rid,)).fetchone()
        return _to_task(r) if r is not None else None

    def __len__(self) -> int:
        with self._lock:
            self._expire(time.time())
            return self._count_pending()

    def enqueue(self, event: ChatEvent, bypass_cooldown: bool = False) -> tuple[str, QueuedTask | None, int]:
        now = time.time()
        text = event.text.strip()
        norm = normalize_for_similarity(event.text)
        with self._lock:
            expired = self._expire(now)
            if not bypass_cooldown:
                last = self._conn.execute(
                    'SELECT MAX(created_ts) FROM pending_queue WHERE user_id = ?', (event.user_id,)
                ).fetchone()[0]
                if last is not None and (now - last) < config.CHAT_USER_COOLDOWN_SECONDS:
                    return 'cooldown_dropped', None, expired
            priority = classify_priority(event)
            recent = self._conn.execute(
                'SELECT id, usernames, dedup_key FROM pending_queue WHERE status = ? AND priority = ? AND created_ts >= ?',
                (_PENDING, priority, now - config.CHAT_DEDUP_WINDOW_SECONDS),
            ).fetchall()
            for r in recent:
                ratio = SequenceMatcher(None, norm, r['dedup_key'] or '').ratio()
                if ratio < config.CHAT_DEDUP_SIMILARITY_THRESHOLD:
                    continue
                names = json.loads(r['usernames'] or '[]')
                if event.username not in names:
                    names.append(event.username)
                self._conn.execute(
                    'UPDATE pending_queue SET usernames = ?, merged_count = merged_count + 1, expires_at = MAX(expires_at, ?) WHERE id = ?',
                    (json.dumps(names), now + config.CHAT_MESSAGE_TTL_SECONDS, r['id']),
                )
                return 'deduplicated', self._task_by_id(int(r['id'])), expired
            if self._count_pending() >= config.CHAT_QUEUE_MAX_SIZE:
                if priority != config.PRIORITY_BUY_INTENT:
                    return 'full_dropped', None, expired
                victim = self._conn.execute(
                    'SELECT id FROM pending_queue WHERE status = ? AND priority > ? ORDER BY created_ts ASC LIMIT 1',
                    (_PENDING, config.PRIORITY_BUY_INTENT),
                ).fetchone()
                if victim is None:
                    return 'full_dropped', None, expired
                self._conn.execute('UPDATE pending_queue SET status = ? WHERE id = ?', (_SKIPPED, victim['id']))
            rid = self._insert({
                'viewer_name': event.username,
                'question': text,
                'status': _PENDING,
                'priority': priority,
                'usernames': json.dumps([event.username]),
                'combined_text': text,
                'event_type': event.event_type,
                'platform': event.platform,
                'merged_count': 1,
                'whisper': '',
                'source': 'chat',
                'expires_at': now + config.CHAT_MESSAGE_TTL_SECONDS,
                'dedup_key': norm,
                'user_id': event.user_id,
                'created_ts': now,
            })
            return 'enqueued', self._task_by_id(rid), expired

    def enqueue_system_task(self, priority: int, text: str, source: str, whisper: str = '') -> QueuedTask:
        now = time.time()
        clean = text.strip()
        with self._lock:
            rid = self._insert({
                'viewer_name': config.PERSONA_NAME,
                'question': clean,
                'status': _PENDING,
                'priority': priority,
                'usernames': json.dumps([config.PERSONA_NAME]),
                'combined_text': clean,
                'event_type': 'system',
                'platform': 'internal',
                'merged_count': 1,
                'whisper': whisper,
                'source': source,
                'expires_at': now + config.CHAT_MESSAGE_TTL_SECONDS,
                'dedup_key': normalize_for_similarity(text),
                'user_id': '',
                'created_ts': now,
            })
            return self._task_by_id(rid)  # type: ignore[return-value]

    def pop_ready(self) -> tuple[QueuedTask | None, int]:
        now = time.time()
        with self._lock:
            expired = self._expire(now)
            r = self._conn.execute(
                'SELECT * FROM pending_queue WHERE status = ? ORDER BY priority ASC, id ASC LIMIT 1',
                (_PENDING,),
            ).fetchone()
            if r is None:
                return None, expired
            self._conn.execute('UPDATE pending_queue SET status = ? WHERE id = ?', (_PROCESSING, r['id']))
            return _to_task(r), expired

    async def wait_for_item(self, timeout_seconds: float) -> bool:
        deadline = time.monotonic() + timeout_seconds
        while True:
            with self._lock:
                if self._count_pending() > 0:
                    return True
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return False
            await asyncio.sleep(min(0.05, remaining))

    def mark_done(self, task_id: str, status: str = _ANSWERED) -> None:
        rid = int(task_id.rsplit('-', 1)[1])
        with self._lock:
            self._conn.execute(
                'UPDATE pending_queue SET status = ? WHERE id = ? AND status = ?',
                (status, rid, _PROCESSING),
            )

    def clear(self) -> int:
        with self._lock:
            count = self._conn.execute(
                'UPDATE pending_queue SET status = ? WHERE status = ?', (_SKIPPED, _PENDING)
            ).rowcount
        _log.info('Cleared %d queued chat tasks', count)
        return count

    def snapshot(self) -> list[dict[str, Any]]:
        now = time.time()
        with self._lock:
            self._expire(now)
            rows = self._conn.execute(
                'SELECT * FROM pending_queue WHERE status = ? ORDER BY priority ASC, created_ts ASC LIMIT 25',
                (_PENDING,),
            ).fetchall()
        return [
            {
                'task_id': _task_id(int(r['id'])),
                'priority': r['priority'],
                'usernames': json.loads(r['usernames'] or '[]'),
                'text': r['combined_text'],
                'merged_count': r['merged_count'],
                'platform': r['platform'],
                'source': r['source'],
                'ttl_remaining_s': round(max(0.0, float(r['expires_at'] or 0.0) - now), 1),
            }
            for r in rows
        ]
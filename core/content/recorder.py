# Penanda timestamp beat untuk mode Rekam Konten (F6-01). Dipulihkan atas permintaan admin.
# Sistem tidak memanggil StartRecord atau StopRecord: admin menekan rekam di OBS sendiri.
# Titik nol (anchor) dicatat saat admin menekan mulai rekam di web, lewat event record_started.
from __future__ import annotations

import json
import os
import sqlite3
import time

from core.scripts import config

_BEAT_COLUMNS = {'start': 'rec_start_ms', 'end': 'rec_end_ms'}


def _connect():
    db_path = str(config.ADMIN_DB_PATH)
    if not os.path.exists(db_path):
        return None
    return sqlite3.connect(db_path)


def _now_ms():
    return int(time.time() * 1000)


def _anchor_ms(conn, session_id):
    row = conn.execute(
        'SELECT payload_json FROM content_events WHERE session_id = ? AND tipe = ? ORDER BY id DESC LIMIT 1',
        (session_id, 'record_started'),
    ).fetchone()
    if row is None or not row[0]:
        return None
    return int(json.loads(row[0])['anchor_ms'])


def _insert_event(session_id, tipe, payload):
    conn = _connect()
    if conn is None:
        return False
    try:
        conn.execute(
            'INSERT INTO content_events (session_id, tipe, payload_json) VALUES (?, ?, ?)',
            (session_id, tipe, json.dumps(payload)),
        )
        conn.commit()
        return True
    except sqlite3.Error:
        return False
    finally:
        conn.close()


def mark_record_started(session_id):
    return _insert_event(session_id, 'record_started', {'anchor_ms': _now_ms()})


def mark_record_stopped(session_id):
    return _insert_event(session_id, 'record_stopped', {'at_ms': _now_ms()})


def _mark_beat(session_id, item_id, edge):
    column = _BEAT_COLUMNS[edge]
    conn = _connect()
    if conn is None:
        return None
    try:
        anchor = _anchor_ms(conn, session_id)
        if anchor is None:
            return None
        offset = max(0, _now_ms() - anchor)
        cur = conn.execute(
            'UPDATE content_plan_items SET ' + column + ' = ?, version = version + 1 WHERE id = ? AND session_id = ?',
            (offset, item_id, session_id),
        )
        conn.commit()
        return offset if cur.rowcount == 1 else None
    except sqlite3.Error:
        return None
    finally:
        conn.close()


def mark_beat_start(session_id, item_id):
    return _mark_beat(session_id, item_id, 'start')


def mark_beat_end(session_id, item_id):
    return _mark_beat(session_id, item_id, 'end')

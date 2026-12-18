# Fungsi baca untuk dashboard Rekam Konten. Hanya SELECT, tidak mengubah data.
# Dipulihkan atas permintaan admin.
from __future__ import annotations

import os
import sqlite3

from core.scripts import config


def _connect():
    db_path = str(config.ADMIN_DB_PATH)
    if not os.path.exists(db_path):
        return None
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    return conn


def list_sessions(limit=50):
    conn = _connect()
    if conn is None:
        return []
    try:
        from core.content.sessions import ensure_schema
        ensure_schema(conn)
        rows = conn.execute(
            'SELECT id, name, mode, status, started_at, ended_at FROM content_sessions ORDER BY id DESC LIMIT ?',
            (max(1, min(int(limit), 200)),),
        ).fetchall()
        return [dict(r) for r in rows]
    except sqlite3.Error:
        return []
    finally:
        conn.close()


def get_plan(session_id):
    conn = _connect()
    if conn is None:
        return []
    try:
        rows = conn.execute(
            'SELECT * '
            'FROM content_plan_items WHERE session_id = ? ORDER BY urutan, id',
            (session_id,),
        ).fetchall()
        return [dict(r) for r in rows]
    except sqlite3.Error:
        return []
    finally:
        conn.close()


def get_events(session_id, limit=100):
    conn = _connect()
    if conn is None:
        return []
    try:
        rows = conn.execute(
            'SELECT id, tipe, payload_json, created_at FROM content_events '
            'WHERE session_id = ? ORDER BY id DESC LIMIT ?',
            (session_id, max(1, min(int(limit), 500))),
        ).fetchall()
        return [dict(r) for r in rows]
    except sqlite3.Error:
        return []
    finally:
        conn.close()


NL = chr(10)

def format_plan_block(session_id):
    if not session_id:
        return ''
    conn = _connect()
    if conn is None:
        return ''
    try:
        row = conn.execute('SELECT name FROM content_sessions WHERE id = ?', (session_id,)).fetchone()
        name = row[0] if row and row[0] else 'tanpa nama'
        rows = conn.execute('SELECT urutan, judul, catatan, status FROM content_plan_items WHERE session_id = ? ORDER BY urutan, id', (session_id,)).fetchall()
    except sqlite3.Error:
        return ''
    finally:
        conn.close()
    lines = ['[PLAN SESI: ' + str(name) + ']']
    for r in rows:
        lines.append(str(r[0]) + '. ' + str(r[1]) + ' [' + str(r[3]) + ']' + ((' - ' + str(r[2])) if r[2] else ''))
    if not rows:
        lines.append('(plan masih kosong)')
    lines.append('[/PLAN SESI]')
    return NL.join(lines) + NL + NL

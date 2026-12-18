# Siklus hidup sesi rekam konten (tabel content_sessions, F2-01). Gagal diam-diam bila DB atau tabel belum ada.
from __future__ import annotations

import os
import sqlite3

from core.scripts import config


def _connect() -> sqlite3.Connection | None:
    db_path = str(config.ADMIN_DB_PATH)
    if not os.path.exists(db_path):
        return None
    return sqlite3.connect(db_path)


def open_content_session() -> int | None:
    # Perbaikan: sebelumnya gagal diam-diam (return None) bila tabel belum ada.
    # Sekarang tabel dibuat dulu (skema sama dengan admin_db.py), dan alasan gagal dicatat ke log.
    import logging
    log = logging.getLogger('ViLulu.content')
    conn = _connect()
    if conn is None:
        log.warning('open_content_session: admin.db tidak ditemukan di %s', config.ADMIN_DB_PATH)
        return None
    try:
        conn.execute("CREATE TABLE IF NOT EXISTS content_sessions (id INTEGER PRIMARY KEY AUTOINCREMENT, mode TEXT NOT NULL DEFAULT 'content_recording', status TEXT NOT NULL DEFAULT 'aktif', started_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP, ended_at TIMESTAMP)")
        conn.execute("CREATE TABLE IF NOT EXISTS content_plan_items (id INTEGER PRIMARY KEY AUTOINCREMENT, session_id INTEGER NOT NULL, urutan INTEGER NOT NULL DEFAULT 0, judul TEXT NOT NULL, catatan TEXT, status TEXT NOT NULL DEFAULT 'belum', version INTEGER NOT NULL DEFAULT 1, rec_start_ms INTEGER, rec_end_ms INTEGER)")
        row = conn.execute("SELECT id FROM content_sessions ORDER BY id DESC LIMIT 1").fetchone()
        if row:
            return int(row[0])
        cur = conn.execute("INSERT INTO content_sessions (mode, status) VALUES ('content_recording', 'aktif')")
        conn.commit()
        return int(cur.lastrowid)
    except sqlite3.Error as exc:
        log.warning('open_content_session gagal: %s', exc)
        return None
    finally:
        conn.close()


def close_content_session(session_id: int | None) -> None:
    if session_id is None:
        return
    conn = _connect()
    if conn is None:
        return
    try:
        conn.execute(
            "UPDATE content_sessions SET status = 'selesai', ended_at = CURRENT_TIMESTAMP WHERE id = ? AND status = 'aktif'",
            (session_id,),
        )
        conn.commit()
    except sqlite3.Error:
        pass
    finally:
        conn.close()


def ensure_schema(conn):
    conn.execute("CREATE TABLE IF NOT EXISTS content_sessions (id INTEGER PRIMARY KEY AUTOINCREMENT, mode TEXT NOT NULL DEFAULT 'content_recording', status TEXT NOT NULL DEFAULT 'aktif', started_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP, ended_at TIMESTAMP)")
    if 'name' not in [r[1] for r in conn.execute("PRAGMA table_info(content_sessions)")]:
        conn.execute("ALTER TABLE content_sessions ADD COLUMN name TEXT")
    conn.execute("CREATE TABLE IF NOT EXISTS content_plan_items (id INTEGER PRIMARY KEY AUTOINCREMENT, session_id INTEGER NOT NULL, urutan INTEGER NOT NULL DEFAULT 0, judul TEXT NOT NULL, catatan TEXT, status TEXT NOT NULL DEFAULT 'belum', version INTEGER NOT NULL DEFAULT 1, rec_start_ms INTEGER, rec_end_ms INTEGER)")
    conn.execute("CREATE TABLE IF NOT EXISTS admin_chat_log (id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL, source TEXT, message TEXT)")
    if 'session_id' not in [r[1] for r in conn.execute("PRAGMA table_info(admin_chat_log)")]:
        conn.execute("ALTER TABLE admin_chat_log ADD COLUMN session_id INTEGER")


def create_session(name):
    conn = _connect()
    if conn is None:
        return None
    try:
        ensure_schema(conn)
        cur = conn.execute("INSERT INTO content_sessions (mode, status, name) VALUES ('content_recording', 'aktif', ?)", (name,))
        conn.commit()
        return int(cur.lastrowid)
    except sqlite3.Error:
        return None
    finally:
        conn.close()


def rename_session(session_id, name):
    conn = _connect()
    if conn is None:
        return False
    try:
        ensure_schema(conn)
        cur = conn.execute("UPDATE content_sessions SET name = ? WHERE id = ?", (name, session_id))
        conn.commit()
        return cur.rowcount == 1
    except sqlite3.Error:
        return False
    finally:
        conn.close()

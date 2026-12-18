"""Admin Database module for ViLulu agent handling queue, system state, memory, stream notes, and SQL logs."""

from __future__ import annotations

import sqlite3
from pathlib import Path
from core.scripts import config
from core.telemetry.logger import get_logger

_log = get_logger("db.admin_db")
ADMIN_DB_PATH = Path(config.ADMIN_DB_PATH)


def get_admin_connection() -> sqlite3.Connection:
    """Get SQLite connection to admin.db with Row factory."""
    ADMIN_DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(ADMIN_DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_admin_db() -> None:
    """Initialize Admin SQLite database tables."""
    _log.info("Initializing Admin SQLite database schema at %s", ADMIN_DB_PATH)
    conn = get_admin_connection()
    cursor = conn.cursor()

    # Queue Table
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS pending_queue (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        viewer_name TEXT NOT NULL,
        question TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'pending',
        sql_query TEXT,
        sql_result TEXT,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """)

    # System State Table
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS system_state (
        key TEXT PRIMARY KEY,
        value TEXT NOT NULL,
        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """)

    # Viewer Memory Table
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS viewer_memory (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        viewer_name TEXT NOT NULL,
        fact_key TEXT NOT NULL,
        fact_value TEXT NOT NULL,
        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UNIQUE(viewer_name, fact_key)
    )
    """)

    # Stream Notes / Long-Term Context Table (Persistent LLM Notes)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS stream_notes (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        session_id TEXT DEFAULT 'live_default',
        viewer_name TEXT,
        note_type TEXT DEFAULT 'context',
        note_content TEXT NOT NULL,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """)

    # SQL Logs Table
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS sql_logs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        question_id INTEGER,
        sql_query TEXT NOT NULL,
        status TEXT NOT NULL,
        result_summary TEXT,
        error_message TEXT,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """)

    # Tabel mode Rekam Konten (F2-01). Ditambahkan agar mode live tidak terpengaruh.
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS content_sessions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        mode TEXT NOT NULL DEFAULT 'content_recording',
        status TEXT NOT NULL DEFAULT 'aktif',
        started_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        ended_at TIMESTAMP
    )
    """)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS content_plan_items (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        session_id INTEGER NOT NULL,
        urutan INTEGER NOT NULL DEFAULT 0,
        judul TEXT NOT NULL,
        catatan TEXT,
        status TEXT NOT NULL DEFAULT 'belum',
        version INTEGER NOT NULL DEFAULT 1,
        rec_start_ms INTEGER,
        rec_end_ms INTEGER
    )
    """)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS content_events (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        session_id INTEGER NOT NULL,
        tipe TEXT NOT NULL,
        payload_json TEXT,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS content_frames (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        session_id INTEGER NOT NULL,
        path_file TEXT NOT NULL,
        phash TEXT,
        dikirim_ke_llm INTEGER NOT NULL DEFAULT 0,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """)
    conn.commit()
    conn.close()

GEMINI_TAB_TARGET_KEY = "wmb_relay_tab_target"


def _ensure_system_state_table(conn: sqlite3.Connection) -> None:
    conn.execute("""
    CREATE TABLE IF NOT EXISTS system_state (
        key TEXT PRIMARY KEY,
        value TEXT NOT NULL,
        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """)


def get_system_state(key: str, default: str = "", db_path: Path | None = None) -> str:
    """Read a key from admin.db system_state table."""
    target_db = Path(db_path) if db_path is not None else Path(config.ADMIN_DB_PATH)
    if not target_db.exists():
        return default
    conn = sqlite3.connect(target_db)
    try:
        _ensure_system_state_table(conn)
        row = conn.execute("SELECT value FROM system_state WHERE key = ?", (key,)).fetchone()
        return str(row[0]) if row is not None and row[0] is not None else default
    finally:
        conn.close()


def has_system_state(key: str, db_path: Path | None = None) -> bool:
    """Return True if key exists in admin.db system_state table."""
    target_db = Path(db_path) if db_path is not None else Path(config.ADMIN_DB_PATH)
    if not target_db.exists():
        return False
    conn = sqlite3.connect(target_db)
    try:
        _ensure_system_state_table(conn)
        row = conn.execute("SELECT 1 FROM system_state WHERE key = ?", (key,)).fetchone()
        return row is not None
    finally:
        conn.close()


def set_system_state(key: str, value: str, db_path: Path | None = None) -> None:
    """Upsert a key-value entry in admin.db system_state table."""
    target_db = Path(db_path) if db_path is not None else Path(config.ADMIN_DB_PATH)
    target_db.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(target_db)
    try:
        _ensure_system_state_table(conn)
        conn.execute(
            """
            INSERT INTO system_state (key, value, updated_at)
            VALUES (?, ?, CURRENT_TIMESTAMP)
            ON CONFLICT(key) DO UPDATE SET
                value = excluded.value,
                updated_at = CURRENT_TIMESTAMP
            """,
            (key, value),
        )
        conn.commit()
    finally:
        conn.close()


def get_gemini_tab_target(db_path: Path | None = None) -> str:
    """Load persisted Gemini Web relay tab target from admin.db (with env fallback)."""
    if has_system_state(GEMINI_TAB_TARGET_KEY, db_path=db_path):
        return get_system_state(GEMINI_TAB_TARGET_KEY, default="", db_path=db_path).strip()
    return str(getattr(config, "WMB_RELAY_TAB_TARGET", "") or "").strip()


def set_gemini_tab_target(value: str, db_path: Path | None = None) -> str:
    """Persist Gemini Web relay tab target into admin.db and sync runtime config."""
    clean = (value or "").strip()
    set_system_state(GEMINI_TAB_TARGET_KEY, clean, db_path=db_path)
    if db_path is None:
        config.WMB_RELAY_TAB_TARGET = clean
    return clean

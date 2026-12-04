"""Admin Database module for ViLulu agent handling queue, system state, memory, stream notes, and SQL logs."""

from __future__ import annotations

import sqlite3
from pathlib import Path
from core.scripts import config
from core.telemetry.logger import get_logger

_log = get_logger("db.admin_db")
ADMIN_DB_PATH = Path(config.PROJECT_ROOT) / "data" / "admin.db"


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

    conn.commit()
    conn.close()

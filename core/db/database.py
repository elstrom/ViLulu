"""Database module for ViLulu master catalog including products, faqs, and japan_kuji_releases."""

from __future__ import annotations

import sqlite3
from pathlib import Path
from core.scripts import config
from core.telemetry.logger import get_logger

_log = get_logger("db.database")
DB_PATH = Path(config.PROJECT_ROOT) / "data" / "vilulu.db"


def get_connection() -> sqlite3.Connection:
    """Get SQLite connection to vilulu.db with Row factory."""
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    """Initialize Master SQLite database tables."""
    _log.info("Initializing SQLite database schema at %s", DB_PATH)
    conn = get_connection()
    cursor = conn.cursor()

    # Products Table
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS products (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        category TEXT NOT NULL,
        price INTEGER NOT NULL,
        stock INTEGER NOT NULL DEFAULT 0,
        description TEXT
    )
    """)

    # FAQs Table
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS faqs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        question TEXT NOT NULL,
        answer TEXT NOT NULL
    )
    """)

    # Japan Kuji Releases Table (Point 3: Japanese Kuji Catalog & Cache)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS japan_kuji_releases (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        title TEXT NOT NULL,
        franchise TEXT NOT NULL,
        publisher TEXT DEFAULT 'Bandai Spirits',
        release_date TEXT,
        ticket_price_yen INTEGER,
        prizes_summary TEXT,
        image_url TEXT,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """)

    conn.commit()
    conn.close()

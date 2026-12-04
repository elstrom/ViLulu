"""Coordinator module for ViLulu agent handling dynamic triggers, quad-tag parsing (<speak>, <sql>, <note>, <search>), and safe async execution."""

from __future__ import annotations

import asyncio
import re
import sqlite3
import urllib.parse
import urllib.request
import json
from pathlib import Path
from typing import Any

from core.db.admin_db import get_admin_connection
from core.db.database import get_connection
from core.scripts import config
from core.telemetry.logger import get_logger

_log = get_logger("agent.coordinator")

TOOLS_GUIDE_PATH = Path(config.PROJECT_ROOT) / "data" / "instructions" / "tools_guide.txt"

SPEAK_PATTERN = re.compile(r"<speak>(.*?)</speak>", re.DOTALL)
SQL_PATTERN = re.compile(r"<sql>(.*?)</sql>", re.DOTALL)
NOTE_PATTERN = re.compile(r"<note>(.*?)</note>", re.DOTALL)
SEARCH_PATTERN = re.compile(r"<search>(.*?)</search>", re.DOTALL)

# Regex pattern to enforce strict read-only queries
FORBIDDEN_SQL_PATTERN = re.compile(
    r"\b(INSERT|UPDATE|DELETE|DROP|ALTER|CREATE|TRUNCATE|REPLACE|ATTACH|DETACH|VACUUM|REINDEX)\b",
    re.IGNORECASE,
)


class AgentCoordinator:
    """Orchestrates dynamic tool guidance injection, tag parsing (<speak>, <sql>, <note>, <search>), and safe background processing."""

    def __init__(self) -> None:
        self._tools_guide_cache: str | None = None

    def get_tools_instruction(self) -> str:
        """Load dynamic tools guidance file (zero-downtime update support)."""
        if TOOLS_GUIDE_PATH.exists():
            try:
                return TOOLS_GUIDE_PATH.read_text(encoding="utf-8")
            except Exception as exc:
                _log.error("Failed reading tools guide: %s", exc)
        return "[Tools guide file unavailable.]"

    def parse_response_tags(self, response_text: str) -> dict[str, list[str]]:
        """Extract <speak>, <sql>, <note>, and <search> contents from LLM text."""
        speak_matches = SPEAK_PATTERN.findall(response_text)
        sql_matches = SQL_PATTERN.findall(response_text)
        note_matches = NOTE_PATTERN.findall(response_text)
        search_matches = SEARCH_PATTERN.findall(response_text)

        return {
            "speak": [m.strip() for m in speak_matches if m.strip()],
            "sql": [m.strip() for m in sql_matches if m.strip()],
            "note": [m.strip() for m in note_matches if m.strip()],
            "search": [m.strip() for m in search_matches if m.strip()],
        }

    def save_stream_note(self, note_content: str, viewer_name: str | None = None, session_id: str = "live_default") -> None:
        """Persist self-generated LLM context note to stream_notes table in admin.db."""
        try:
            conn = get_admin_connection()
            cursor = conn.cursor()
            cursor.execute(
                """
                INSERT INTO stream_notes (session_id, viewer_name, note_content)
                VALUES (?, ?, ?)
                """,
                (session_id, viewer_name, note_content),
            )
            conn.commit()
            conn.close()
            _log.info("Saved stream context note for viewer [%s]: %s", viewer_name, note_content[:60])
        except Exception as exc:
            _log.error("Failed saving stream note to admin.db: %s", exc)

    def execute_web_search(self, query: str) -> str:
        """Perform lightweight web search for real-time info / Japanese Kuji releases."""
        _log.info("Performing web search for query: %s", query)
        try:
            # DuckDuckGo HTML/Lite search wrapper (zero API cost)
            encoded_query = urllib.parse.quote(query)
            url = f"https://html.duckduckgo.com/html/?q={encoded_query}"
            req = urllib.request.Request(
                url, 
                headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}
            )
            with urllib.request.urlopen(req, timeout=3.0) as resp:
                html = resp.read().decode("utf-8", errors="ignore")
                # Extract snippets
                snippets = re.findall(r'<a class="result__snippet"[^>]*>(.*?)</a>', html, re.DOTALL)
                clean_snippets = [re.sub(r'<[^>]+>', '', s).strip() for s in snippets[:3]]
                if clean_snippets:
                    return "\n".join(f"- {s}" for s in clean_snippets)
                return "Informasi tidak ditemukan di web."
        except Exception as exc:
            _log.error("Web search execution error: %s", exc)
            return f"Gagal melakukan pencarian web: {exc}"

    async def execute_background_search(self, query: str, timeout: float = 4.0) -> str:
        """Async wrapper for web search with timeout."""
        try:
            return await asyncio.wait_for(
                asyncio.to_thread(self.execute_web_search, query),
                timeout=timeout
            )
        except asyncio.TimeoutError:
            _log.error("Web search timed out for query: %s", query)
            return "Pencarian web mengalami timeout."

    def _validate_sql_query(self, sql_query: str) -> None:
        """Check if query is strictly READ-ONLY (SELECT / PRAGMA / WITH only)."""
        cleaned = sql_query.strip()
        if FORBIDDEN_SQL_PATTERN.search(cleaned):
            raise ValueError("Forbidden SQL command detected. Only read-only queries are allowed.")
        if not (cleaned.upper().startswith("SELECT") or cleaned.upper().startswith("PRAGMA") or cleaned.upper().startswith("WITH")):
            raise ValueError("Query must start with SELECT, PRAGMA, or WITH.")

    def _raw_execute_sql(self, sql_query: str) -> list[dict[str, Any]]:
        """Synchronous SQLite query execution worker."""
        self._validate_sql_query(sql_query)
        conn = get_connection()
        cursor = conn.cursor()
        cursor.execute(sql_query)
        
        result_data: list[dict[str, Any]] = []
        if cursor.description:
            columns = [col[0] for col in cursor.description]
            rows = cursor.fetchall()
            result_data = [dict(zip(columns, row)) for row in rows]
        conn.close()
        return result_data

    async def execute_background_sql(self, question_id: int | None, sql_query: str, timeout: float = 2.0) -> dict[str, Any]:
        """Execute SQL query safely with read-only validation, 2-second timeout, and explicit feedback."""
        _log.info("Executing background SQL query for QID %s: %s", question_id, sql_query)
        result_data: list[dict[str, Any]] = []
        status = "success"
        error_msg = None
        message = "Data retrieved successfully."

        try:
            result_data = await asyncio.wait_for(
                asyncio.to_thread(self._raw_execute_sql, sql_query),
                timeout=timeout,
            )
            if not result_data:
                message = "Data tidak ditemukan / hasil query kosong."
        except asyncio.TimeoutError:
            status = "error"
            error_msg = f"SQL execution timed out after {timeout} seconds."
            message = "Eksekusi query membutuhkan waktu terlalu lama (timeout)."
            _log.error("Background SQL Timeout for QID %s", question_id)
        except Exception as exc:
            status = "error"
            error_msg = str(exc)
            message = f"Gagal mengeksekusi SQL: {exc}"
            _log.error("Background SQL Execution error: %s", exc)

        try:
            admin_conn = get_admin_connection()
            admin_cursor = admin_conn.cursor()
            admin_cursor.execute(
                """
                INSERT INTO sql_logs (question_id, sql_query, status, result_summary, error_message)
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    question_id,
                    sql_query,
                    status,
                    str(result_data)[:500] if status == "success" else None,
                    error_msg,
                ),
            )
            admin_conn.commit()
            admin_conn.close()
        except Exception as exc:
            _log.error("Failed logging SQL execution to admin.db: %s", exc)

        return {
            "status": status,
            "query": sql_query,
            "count": len(result_data),
            "result": result_data,
            "message": message,
            "error": error_msg,
        }

    def update_background_speaking_state(self, is_speaking: bool) -> None:
        """Toggle is_speaking_background state in admin.db."""
        try:
            val_str = "true" if is_speaking else "false"
            conn = get_admin_connection()
            conn.execute(
                """
                INSERT INTO system_state (key, value, updated_at)
                VALUES ('is_speaking_background', ?, CURRENT_TIMESTAMP)
                ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at
                """,
                (val_str,),
            )
            conn.commit()
            conn.close()
        except Exception as exc:
            _log.error("Failed updating background speaking state: %s", exc)

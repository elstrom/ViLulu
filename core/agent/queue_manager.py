"""Queue Manager module for ViLulu handling admin.db pending queue and state orchestration."""

from __future__ import annotations

import sqlite3
from typing import Any

from core.db.admin_db import get_admin_connection
from core.telemetry.logger import get_logger

_log = get_logger("agent.queue_manager")


class QueueManager:
    """Manages viewer question queue with a maximum limit of 2 pending items."""

    def __init__(self, max_queue_size: int = 2) -> None:
        self.max_queue_size = max_queue_size

    def add_question(self, viewer_name: str, question: str) -> dict[str, Any]:
        """Add question to pending_queue. Drops oldest if queue exceeds max_queue_size."""
        conn = get_admin_connection()
        cursor = conn.cursor()

        try:
            # Count currently pending items
            cursor.execute("SELECT COUNT(*) as cnt FROM pending_queue WHERE status = 'pending'")
            pending_count = cursor.fetchone()["cnt"]

            # If queue is full, mark oldest pending question as 'skipped'
            if pending_count >= self.max_queue_size:
                cursor.execute(
                    """
                    UPDATE pending_queue 
                    SET status = 'skipped' 
                    WHERE id IN (
                        SELECT id FROM pending_queue 
                        WHERE status = 'pending' 
                        ORDER BY id ASC 
                        LIMIT ?
                    )
                    """,
                    (pending_count - self.max_queue_size + 1,),
                )
                _log.info("Queue capacity reached (%d). Marked oldest question as skipped.", self.max_queue_size)

            # Insert new question
            cursor.execute(
                """
                INSERT INTO pending_queue (viewer_name, question, status)
                VALUES (?, ?, 'pending')
                """,
                (viewer_name, question),
            )
            new_id = cursor.lastrowid
            conn.commit()
            _log.info("Added new question [ID %s] from %s to queue.", new_id, viewer_name)
            return {"id": new_id, "viewer_name": viewer_name, "question": question, "status": "pending"}
        except Exception as exc:
            conn.rollback()
            _log.error("Failed adding question to queue: %s", exc)
            return {"error": str(exc)}
        finally:
            conn.close()

    def get_next_question(self) -> dict[str, Any] | None:
        """Fetch and mark the next pending question as 'processing'."""
        conn = get_admin_connection()
        cursor = conn.cursor()
        try:
            cursor.execute(
                """
                SELECT id, viewer_name, question, status 
                FROM pending_queue 
                WHERE status = 'pending' 
                ORDER BY id ASC 
                LIMIT 1
                """,
            )
            row = cursor.fetchone()
            if not row:
                return None

            q_data = dict(row)
            cursor.execute(
                "UPDATE pending_queue SET status = 'processing' WHERE id = ?",
                (q_data["id"],),
            )
            conn.commit()
            return q_data
        except Exception as exc:
            conn.rollback()
            _log.error("Failed retrieving next question: %s", exc)
            return None
        finally:
            conn.close()

    def update_question_result(self, question_id: int, sql_query: str, sql_result: str, status: str = "answered") -> None:
        """Store executed SQL query and result data for a processed question."""
        conn = get_admin_connection()
        cursor = conn.cursor()
        try:
            cursor.execute(
                """
                UPDATE pending_queue 
                SET sql_query = ?, sql_result = ?, status = ? 
                WHERE id = ?
                """,
                (sql_query, sql_result, status, question_id),
            )
            conn.commit()
        except Exception as exc:
            conn.rollback()
            _log.error("Failed updating question result for ID %d: %s", question_id, exc)
        finally:
            conn.close()

    def is_speaking(self) -> bool:
        """Check if background audio/TTS is currently active."""
        conn = get_admin_connection()
        cursor = conn.cursor()
        try:
            cursor.execute("SELECT value FROM system_state WHERE key = 'is_speaking_background'")
            row = cursor.fetchone()
            return row["value"].lower() == "true" if row else False
        finally:
            conn.close()

"""SQLite FAQ search tool executor for ViLulu LLM."""

from __future__ import annotations

from typing import Any

from core.db.database import get_connection
from core.telemetry.logger import get_logger

_log = get_logger("tools.faq")


class FAQToolbox:
    """Provides search_faq tool for querying buyer operational questions from SQLite."""

    async def search_faq(self, args: dict[str, Any]) -> dict[str, Any]:
        """Search FAQ questions, answers, and keywords in SQLite database."""
        query = str(args.get("query", "")).strip()
        if not query:
            return {"query": "", "count": 0, "results": []}

        try:
            conn = get_connection()
            cursor = conn.cursor()
            
            # Match against FTS5 or LIKE search fallback
            search_term = f"%{query}%"
            cursor.execute(
                """
                SELECT category, keywords, question, answer 
                FROM faqs 
                WHERE question LIKE ? OR keywords LIKE ? OR answer LIKE ?
                LIMIT 5
                """,
                (search_term, search_term, search_term),
            )
            rows = cursor.fetchall()
            conn.close()

            results = [
                {
                    "category": row["category"],
                    "keywords": row["keywords"],
                    "question": row["question"],
                    "answer": row["answer"],
                }
                for row in rows
            ]
            return {"query": query, "count": len(results), "results": results}
        except Exception as exc:
            _log.error("Error searching FAQ in SQLite: %s", exc)
            return {"query": query, "count": 0, "results": [], "error": str(exc)}

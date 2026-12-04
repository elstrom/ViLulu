"""Migration script to populate SQLite database (data/vilulu.db) from legacy products.json and faq.json."""

from __future__ import annotations

import json
import sys
from pathlib import Path

# Ensure project root is in sys.path
PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from core.db.database import get_connection, init_db
from core.scripts import config
from core.telemetry.logger import get_logger

_log = get_logger("scripts.migrate_to_sqlite")


def migrate() -> None:
    init_db()
    conn = get_connection()
    cursor = conn.cursor()

    project_root = Path(config.PROJECT_ROOT)

    # 1. Migrate Products
    products_path = project_root / "data" / "catalog" / "products.json"
    if products_path.exists():
        try:
            with open(products_path, "r", encoding="utf-8") as f:
                products = json.load(f)
                migrated_p = 0
                for p in products:
                    p_id = str(p.get("id", "")).strip().upper()
                    if not p_id:
                        continue
                    cursor.execute(
                        """
                        INSERT OR REPLACE INTO products (id, name, price, promo_price, stock, category, description)
                        VALUES (?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            p_id,
                            str(p.get("name", "")),
                            int(p.get("price", 0)),
                            int(p.get("promo_price")) if p.get("promo_price") is not None else None,
                            int(p.get("stock", 0)),
                            str(p.get("category", "")),
                            str(p.get("description", "")),
                        ),
                    )
                    migrated_p += 1
                _log.info("Successfully migrated %d products to SQLite.", migrated_p)
        except Exception as exc:
            _log.error("Failed to migrate products.json: %s", exc)
    else:
        _log.warning("products.json not found at %s", products_path)

    # 2. Migrate FAQs
    faq_path = project_root / "data" / "catalog" / "faq.json"
    if faq_path.exists():
        try:
            with open(faq_path, "r", encoding="utf-8") as f:
                faqs = json.load(f)
                migrated_f = 0
                for f_item in faqs:
                    keywords_val = f_item.get("keywords", [])
                    if isinstance(keywords_val, list):
                        keywords_str = ", ".join(keywords_val)
                    else:
                        keywords_str = str(keywords_val)

                    q_text = str(f_item.get("question", "")).strip()
                    a_text = str(f_item.get("answer", "")).strip()
                    if not q_text or not a_text:
                        continue

                    cursor.execute(
                        """
                        INSERT INTO faqs (category, keywords, question, answer)
                        VALUES (?, ?, ?, ?)
                        """,
                        (
                            str(f_item.get("category", "")),
                            keywords_str,
                            q_text,
                            a_text,
                        ),
                    )
                    migrated_f += 1
                _log.info("Successfully migrated %d FAQ items to SQLite.", migrated_f)
        except Exception as exc:
            _log.error("Failed to migrate faq.json: %s", exc)
    else:
        _log.warning("faq.json not found at %s", faq_path)

    # 3. Populate FTS Virtual Tables
    cursor.execute("DELETE FROM products_fts;")
    cursor.execute("INSERT INTO products_fts(rowid, id, name, description) SELECT rowid, id, name, description FROM products;")

    cursor.execute("DELETE FROM faqs_fts;")
    cursor.execute("INSERT INTO faqs_fts(rowid, question, answer, keywords) SELECT rowid, question, answer, keywords FROM faqs;")

    conn.commit()
    conn.close()
    _log.info("Migration to SQLite completed successfully.")


if __name__ == "__main__":
    migrate()

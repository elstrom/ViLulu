"""Integration & Stress Test Script for ViLulu Agent Architecture."""

from __future__ import annotations

import asyncio
import sqlite3
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from core.agent.coordinator import AgentCoordinator
from core.db.admin_db import get_admin_connection, init_admin_db
from core.db.database import get_connection, init_db
from core.telemetry.logger import get_logger

_log = get_logger("tests.test_coordinator")


async def run_full_debug_suite():
    print("\n=== [1] INITIALIZING DATABASES ===")
    init_db()
    init_admin_db()
    print("-> vilulu.db & admin.db ready.")

    coordinator = AgentCoordinator()

    print("\n=== [2] TESTING DYNAMIC TOOLS GUIDE INJECTION ===")
    instruction = coordinator.get_tools_instruction()
    assert "STRUKTUR TABEL DATABASE" in instruction, "Tools guide text missing schema!"
    print("-> Dynamic tools instruction loaded successfully.")

    print("\n=== [3] TESTING TAG PARSER (<speak> & <sql>) ===")
    mock_llm_response = (
        "<speak>Halo kak, tunggu bentar ya Lulu cek dulu stoknya!</speak>\n"
        "<sql>SELECT name, price, stock FROM products WHERE stock > 0 ORDER BY price ASC LIMIT 2;</sql>"
    )
    parsed = coordinator.parse_response_tags(mock_llm_response)
    print("Parsed result:", parsed)
    assert len(parsed["speak"]) == 1, "Failed to parse <speak> tag"
    assert len(parsed["sql"]) == 1, "Failed to parse <sql> tag"
    print("-> Dual-tag parser working as expected.")

    print("\n=== [4] TESTING ASYNC BACKGROUND SQL EXECUTION ===")
    sql_query = parsed["sql"][0]
    res = await coordinator.execute_background_sql(question_id=1, sql_query=sql_query)
    print("SQL Execution Result:", res)
    assert res["status"] == "success", f"SQL Execution failed: {res.get('error')}"
    print(f"-> Query executed successfully, returned {len(res['result'])} items.")

    print("\n=== [5] TESTING ADMIN DB LOGGING & STATE TOGGLE ===")
    coordinator.update_background_speaking_state(True)
    
    admin_conn = get_admin_connection()
    cursor = admin_conn.cursor()
    
    cursor.execute("SELECT value FROM system_state WHERE key = 'is_speaking_background'")
    state_row = cursor.fetchone()
    assert state_row and state_row["value"] == "true", "Failed to set speaking state in admin.db"
    
    cursor.execute("SELECT * FROM sql_logs ORDER BY id DESC LIMIT 1")
    log_row = cursor.fetchone()
    assert log_row is not None, "SQL execution log not written to admin.db"
    print("Logged query in admin.db:", log_row["sql_query"], "| Status:", log_row["status"])
    
    admin_conn.close()
    print("-> Admin DB state & log verification complete.")

    print("\n=== ALL DEBUG & INTEGRATION TESTS PASSED PERFECTLY ===\n")


if __name__ == "__main__":
    asyncio.run(run_full_debug_suite())

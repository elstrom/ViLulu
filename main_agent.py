"""Main Event Loop and Simulation Runner for ViLulu Live Stream AI Agent."""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from core.agent.coordinator import AgentCoordinator
from core.agent.queue_manager import QueueManager
from core.db.admin_db import init_admin_db
from core.db.database import init_db
from core.telemetry.logger import get_logger

_log = get_logger("main_agent")


class ViLuluAgent:
    """Main agent runner managing dynamic prompt injection, queueing, and background SQL executions."""

    def __init__(self) -> None:
        init_db()
        init_admin_db()
        self.coordinator = AgentCoordinator()
        self.queue_mgr = QueueManager(max_queue_size=2)

    async def mock_llm_first_pass(self, viewer_name: str, question: str) -> str:
        """Simulate first-pass LLM response (detecting if tool info is needed)."""
        q_lower = question.lower()
        if any(keyword in q_lower for keyword in ["stok", "harga", "produk", "faq", "figure", "card", "murah", "mahal"]):
            return "[TooLs]"
        return f"<speak>Makasih udah mampir {viewer_name}! Senang banget bisa ketemu kamu di stream kali ini!</speak>"

    async def mock_llm_second_pass(self, question: str, tools_guide: str) -> str:
        """Simulate second-pass LLM output after receiving dynamic tools instruction."""
        q_lower = question.lower()
        if "goku" in q_lower or "figure" in q_lower:
            return (
                "<speak>Tunggu sebentar yaa kak, Lulu cek database dulu...</speak>\n"
                "<sql>SELECT name, price, stock FROM products WHERE name LIKE '%goku%' OR category = 'figure' ORDER BY price ASC LIMIT 2;</sql>"
            )
        elif "murah" in q_lower or "mahal" in q_lower:
            return (
                "<speak>Bentar ya Lulu carikan produk paling pas buat kamu!</speak>\n"
                "<sql>SELECT name, price, stock FROM products ORDER BY price ASC LIMIT 1;</sql>"
            )
        return (
            "<speak>Bentar ya Lulu check info FAQ toko dulu...</speak>\n"
            "<sql>SELECT question, answer FROM faqs LIMIT 2;</sql>"
        )

    async def process_viewer_message(self, viewer_name: str, question: str) -> dict[str, Any]:
        """End-to-end processing pipeline for a viewer chat message."""
        _log.info("Received chat from [%s]: '%s'", viewer_name, question)
        
        # 1. Enqueue message
        q_item = self.queue_mgr.add_question(viewer_name, question)
        if "error" in q_item:
            return {"status": "error", "message": q_item["error"]}
        
        q_data = self.queue_mgr.get_next_question()
        if not q_data:
            return {"status": "skipped", "message": "Queue full or skipped."}

        q_id = q_data["id"]

        # 2. First Pass LLM
        first_response = await self.mock_llm_first_pass(viewer_name, question)

        # 3. Dynamic Tool Trigger check
        if "[TooLs]" in first_response:
            _log.info("[TooLs] trigger detected for QID %s. Injecting dynamic tools instruction.", q_id)
            tools_instruction = self.coordinator.get_tools_instruction()
            
            # Second Pass LLM with tool context
            llm_output = await self.mock_llm_second_pass(question, tools_instruction)
        else:
            llm_output = first_response

        # 4. Parse response tags (<speak> and <sql>)
        parsed = self.coordinator.parse_response_tags(llm_output)
        speak_texts = parsed["speak"]
        sql_queries = parsed["sql"]

        # 5. Overlap Execution (Speak & SQL in background)
        sql_result = None
        if sql_queries:
            # Simulating avatar TTS speaking in background
            self.coordinator.update_background_speaking_state(True)
            if speak_texts:
                _log.info("[TTS STREAMING] Avatar is speaking: '%s'", speak_texts[0])

            # Execute background SQL in parallel while avatar speaks
            sql_result = await self.coordinator.execute_background_sql(
                question_id=q_id,
                sql_query=sql_queries[0],
                timeout=2.0,
            )
            
            self.coordinator.update_background_speaking_state(False)

        # 6. Final response assembly & queue completion
        summary_result = str(sql_result["result"]) if sql_result else "No SQL Executed"
        self.queue_mgr.update_question_result(
            question_id=q_id,
            sql_query=sql_queries[0] if sql_queries else "",
            sql_result=summary_result,
            status="answered",
        )

        return {
            "status": "success",
            "question_id": q_id,
            "speak": speak_texts,
            "sql_executed": sql_queries,
            "sql_data": sql_result,
        }


async def run_simulation():
    agent = ViLuluAgent()
    print("\n==================================================")
    print("   VILULU LIVE STREAM AGENT - INTEGRATION RUNNER   ")
    print("==================================================\n")

    test_chats = [
        ("User_A", "Halo Min, ada figure Goku gak?"),
        ("User_B", "Paling murah harga berapa ya Kak?"),
        ("User_C", "Siapa namamu host?"),
    ]

    for viewer, msg in test_chats:
        print(f"---> SIMULATING CHAT: [{viewer}]: '{msg}'")
        res = await agent.process_viewer_message(viewer, msg)
        print("Agent Response Pipeline Output:")
        print(f"  - TTS Speech Output  : {res.get('speak')}")
        print(f"  - Executed SQL       : {res.get('sql_executed')}")
        if res.get("sql_data"):
            print(f"  - Background Query Data: {res['sql_data']['result']}")
        print("-" * 50 + "\n")


if __name__ == "__main__":
    asyncio.run(run_simulation())

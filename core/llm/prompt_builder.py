"""Prompt builder enforcing 100% static KV-Cache prefix pinning."""

from __future__ import annotations

from core.scripts import config
from core.engine.events import QueuedTask
from core.llm.memory import SessionMemory


class KVCachePromptBuilder:
    """Constructs Ollama chat messages keeping system prefix byte-identical every turn."""

    def build_messages(
        self,
        task: QueuedTask,
        memory: SessionMemory,
        rag_context: str,
        faq_hint: str,
    ) -> list[dict[str, str]]:
        """Assemble [static system prompt] + [bounded history] + [grounded current turn]."""
        messages: list[dict[str, str]] = [
            {"role": "system", "content": config.PERSONA_LULU_SYSTEM_PROMPT}
        ]
        messages.extend(memory.get_messages())

        speakers = ", ".join(task.usernames)
        sections: list[str] = []
        if memory.summary_text:
            sections.append(f"[Ringkasan Sesi Sebelumnya]\n{memory.summary_text}")
        if rag_context:
            sections.append(f"[Katalog Produk (Gunakan HANYA jika penonton bertanya tentang produk/barang)]\n{rag_context}")
        if faq_hint:
            sections.append(f"[Referensi FAQ]\n{faq_hint}")
        if task.whisper_instruction:
            sections.append(f"[Arahan Operator Live]\n{task.whisper_instruction}")

        if task.merged_count > 1:
            sections.append(
                f"[Pertanyaan Gabungan dari {task.merged_count} penonton ({speakers})]\n"
                f"{task.combined_text}"
            )
        else:
            sections.append(f"[Pesan Penonton ({speakers}) | {task.platform} | {task.event_type}]\n{task.combined_text}")

        sections.append(
            f"Jawab sekarang kepada {speakers} dengan gaya santai, luwes, ekspresif, dan senatural mungkin layaknya streamer beneran. "
            "PENTING: Jangan gunakan emoji apapun! Jawab bebas sesuai konteks pertanyaan penonton tanpa dibatasi; jangan jualan atau menyebut produk jika penonton tidak bertanya soal produk."
        )
        messages.append({"role": "user", "content": "\n\n".join(sections)})
        return messages

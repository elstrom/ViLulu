"""Prompt builder enforcing 100% static KV-Cache prefix pinning."""

from __future__ import annotations

from core.scripts import config
from core.engine.events import QueuedTask
from core.llm.memory import SessionMemory


def _onv_on() -> bool:
    # OnV (vision_on) menandai awal akting di mode rekam. Gagal baca dianggap mati.
    try:
        from core.db.admin_db import get_system_state
        return get_system_state("vision_on", "0").strip() in ("1", "true", "on")
    except Exception:
        return False


REKAM_NOTE = (
    "MODE REKAM: tidak ada penonton. Jawab admin dengan bebas, boleh ngobrol dan bertanya. "
    "Ucapan yang direkam taruh di dalam [[SPEAK]] ... [[/SPEAK]]. "
    "Jika admin minta mulai akting, tulis [AKTING:ON] di luar [[SPEAK]]. "
    "Jika akting sudah selesai, tulis [AKTING:OFF] di luar [[SPEAK]]. "
    "Tidak pakai emoji. Tulis seperti naskah bicara yang rapi, dengan tanda baca untuk jeda dan intonasi."
)
PLAN_NOTE = (
    "[PERINTAH PLAN - WAJIB] Kamu bisa membuat dan mengelola rencana konten sesi lewat baris perintah "
    "DI LUAR [[SPEAK]] (tidak dibacakan). Tulis tepat satu perintah per baris dengan format persis: "
    "PLAN|tambah|judul item|catatan ; "
    "PLAN|ubah|id|judul baru|catatan baru ; "
    "PLAN|status|id|status ; "
    "PLAN|urutan|id|posisi ; "
    "PLAN|hapus|id ; "
    "PLAN|sql|SELECT ... (hanya SELECT). "
    "Gunakan id dari bagian [Plan Sesi]; status yang umum: belum, proses, selesai. "
    "Jika admin meminta rencana/topik/babak jualan, WAJIB buat item-item lewat PLAN|tambah "
    "(minimal 3 langkah yang runtut), jangan hanya menjelaskan rencana di ucapan. "
    "Baris PLAN ditulis setelah [[/SPEAK]], di luar blok ucapan, dan tidak akan dibacakan."
)
PLANNING_NOTE = REKAM_NOTE
ACTING_NOTE = REKAM_NOTE


class KVCachePromptBuilder:
    """Constructs chat messages keeping system prefix byte-identical every turn."""

    def build_messages(
        self,
        task: QueuedTask,
        memory: SessionMemory,
        rag_context: str,
        faq_hint: str,
        mode: str = "live",
        plan_text: str = "",
    ) -> list[dict[str, str]]:
        """Assemble [static system prompt] + [bounded history] + [grounded current turn]."""
        messages: list[dict[str, str]] = [
            {"role": "system", "content": config.PERSONA_LULU_SYSTEM_PROMPT}
        ]


        speakers = ", ".join(task.usernames)
        sections: list[str] = []
        if memory.summary_text:
            sections.append(f"[Previous Session Summary]\n{memory.summary_text}")
        if rag_context:
            sections.append(f"[Product Catalog]\n{rag_context}")
        if faq_hint:
            sections.append(f"[FAQ Reference]\n{faq_hint}")
        if task.whisper_instruction:
            sections.append(f"[ADMIN INSTRUCTION]\n{task.whisper_instruction}")

        if mode == "content_recording":
            acting = bool(plan_text) and _onv_on()
            if plan_text:
                sections.append(f"[Plan Sesi]\n{plan_text}")
            sections.append(f"[Pesan Admin]\n{task.combined_text}")
            sections.append(ACTING_NOTE if acting else PLANNING_NOTE)
            sections.append(PLAN_NOTE)
            messages.append({"role": "user", "content": "\n\n".join(sections)})
            return messages

        if task.merged_count > 1:
            sections.append(
                f"[Combined Viewer Questions from {task.merged_count} viewers ({speakers})]\n"
                f"{task.combined_text}"
            )
        else:
            sections.append(f"[Viewer Message ({speakers}) | {task.platform} | {task.event_type}]\n{task.combined_text}")

        sections.append(
            f"Reply directly to {speakers} right now in a relaxed, expressive, natural live-streamer style, matching the exact question/topic in the viewer message above. "
            "Respond in the language the viewer expects or uses (defaulting to natural casual Indonesian if unspecified, or Japanese/English if requested or spoken by the viewer). "
            "IMPORTANT: Never use any emojis! Avoid repetitive or monotonous openings (such as always mentioning the current time or day). Write cleanly like a spoken script. "
            "Use proper punctuation (commas, periods, exclamation marks, question marks, or ellipses '...') for natural breathing pauses and intonation in F5-TTS. "
            "Do not restrict response length; answer completely according to context. "
        )
        messages.append({"role": "user", "content": "\n\n".join(sections)})
        return messages

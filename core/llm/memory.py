"""Sliding window conversation memory and rolling session summary for KV-Cache efficiency."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field

from core.scripts import config
@dataclass
class SessionMemory:
    """Maintains 8-12 recent turns and a concise summary to stay inside the 1.5K-3.5K token budget."""

    _turns: deque[dict[str, str]] = field(
        default_factory=lambda: deque(maxlen=config.MEMORY_SLIDING_WINDOW_TURNS * 2)
    )
    _discussed_products: list[str] = field(default_factory=list)
    _summary_text: str = ""

    def record_turn(
        self,
        user_content: str,
        assistant_content: str,
        product_names: list[str],
    ) -> None:
        """Append one user/assistant interaction and refresh compact session summary."""
        self._turns.append({"role": "user", "content": user_content})
        self._turns.append({"role": "assistant", "content": assistant_content})
        for name in product_names:
            if name and name not in self._discussed_products:
                self._discussed_products.append(name)
        self._discussed_products = self._discussed_products[-6:]
        if self._discussed_products:
            joined = ", ".join(self._discussed_products)
            self._summary_text = f"Produk terakhir dibahas: {joined}."[: config.MEMORY_SUMMARY_MAX_CHARS]

    def get_messages(self) -> list[dict[str, str]]:
        """Return bounded historical messages fitting inside the configured token ceiling."""
        selected: list[dict[str, str]] = []
        char_budget = config.MEMORY_TARGET_MAX_TOKENS * config.APPROX_CHARS_PER_TOKEN
        used_chars = len(config.PERSONA_LULU_SYSTEM_PROMPT) + len(self._summary_text)
        for msg in reversed(self._turns):
            msg_len = len(msg["content"])
            if used_chars + msg_len > char_budget and selected:
                break
            selected.append(msg)
            used_chars += msg_len
        selected.reverse()
        return selected

    @property
    def summary_text(self) -> str:
        return self._summary_text

    def clear(self) -> None:
        self._turns.clear()
        self._discussed_products.clear()
        self._summary_text = ""

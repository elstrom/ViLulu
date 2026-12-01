"""Adaptive sentence-level and first-clause streaming text chunker."""

from __future__ import annotations

from core.scripts import config
class AdaptiveTextChunker:
    """Splits streaming LLM token deltas into natural TTS clauses without waiting for full response."""

    def __init__(self) -> None:
        self._buffer: str = ""
        self._first_clause_emitted: bool = False

    def reset(self) -> None:
        self._buffer = ""
        self._first_clause_emitted = False

    def feed(self, delta: str) -> list[str]:
        """Append incoming token delta and return any ready speech clauses."""
        if not delta:
            return []
        self._buffer += delta
        emitted: list[str] = []

        while True:
            clause = self._try_pop_clause()
            if clause is None:
                break
            emitted.append(clause)
            self._first_clause_emitted = True

        return emitted

    @staticmethod
    def _is_valid_boundary(stripped: str, idx: int) -> bool:
        """Return True when punctuation at idx is a true clause break rather than a number separator."""
        ch = stripped[idx]
        if ch in (".", ","):
            prev_is_digit = idx > 0 and stripped[idx - 1].isdigit()
            if idx + 1 >= len(stripped):
                # Wait for next token if punctuation immediately follows a digit (e.g. 'Rp89.' + '000')
                return not prev_is_digit
            next_ch = stripped[idx + 1]
            if prev_is_digit and next_ch.isdigit():
                return False
        if ch == ":" and idx > 0 and stripped[idx - 1].isdigit() and idx + 1 < len(stripped) and stripped[idx + 1].isdigit():
            return False
        return True

    def _try_pop_clause(self) -> str | None:
        stripped = self._buffer.lstrip()
        if not stripped:
            return None

        words = stripped.split()
        word_count = len(words)

        # First-Clause Flush: emit quickly once min words + any soft/hard punctuation appear
        if not self._first_clause_emitted:
            if word_count >= config.CHUNKER_FIRST_CLAUSE_MIN_WORDS:
                for idx, ch in enumerate(stripped):
                    if (ch in config.CHUNKER_HARD_DELIMITERS) and self._is_valid_boundary(stripped, idx):
                        prefix = stripped[: idx + 1].strip()
                        if len(prefix.split()) >= config.CHUNKER_FIRST_CLAUSE_MIN_WORDS:
                            self._buffer = stripped[idx + 1 :]
                            return prefix
            if word_count >= config.CHUNKER_MAX_CLAUSE_WORDS:
                for idx, ch in enumerate(stripped):
                    if (ch in config.CHUNKER_HARD_DELIMITERS or ch in config.CHUNKER_SOFT_DELIMITERS) and self._is_valid_boundary(stripped, idx):
                        prefix = stripped[: idx + 1].strip()
                        self._buffer = stripped[idx + 1 :]
                        return prefix
            return None

        # Subsequent clauses: prefer hard sentence boundaries, cap length on soft delimiters
        for idx, ch in enumerate(stripped):
            if ch in config.CHUNKER_HARD_DELIMITERS and self._is_valid_boundary(stripped, idx):
                prefix = stripped[: idx + 1].strip()
                if prefix:
                    self._buffer = stripped[idx + 1 :]
                    return prefix

        if word_count >= config.CHUNKER_MAX_CLAUSE_WORDS:
            for idx, ch in enumerate(stripped):
                if (
                    (ch in config.CHUNKER_HARD_DELIMITERS or ch in config.CHUNKER_SOFT_DELIMITERS)
                    and self._is_valid_boundary(stripped, idx)
                    and len(stripped[: idx + 1].split()) >= config.CHUNKER_FIRST_CLAUSE_MIN_WORDS
                ):
                    prefix = stripped[: idx + 1].strip()
                    self._buffer = stripped[idx + 1 :]
                    return prefix
            return None

        return None

    def flush(self) -> str | None:
        """Flush any trailing text remaining in buffer at stream end."""
        remaining = " ".join(self._buffer.strip().split())
        self._buffer = ""
        return remaining or None

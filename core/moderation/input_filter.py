"""Ultra-fast Pre-LLM input moderation filter (< 5 ms in RAM)."""

from __future__ import annotations

import re
from dataclasses import dataclass
from urllib.parse import urlparse

from core.scripts import config
_URL_RE = re.compile(r"(?:https?://|www\.)[^\s]+", re.IGNORECASE)
_REPEATED_CHAR_RE = re.compile(rf"(.)\1{{{config.MODERATION_MAX_REPEATED_CHAR_RUN - 1},}}")
_PROFANITY_PATTERNS = [
    re.compile(rf"\b{re.escape(word)}\b", re.IGNORECASE)
    for word in config.MODERATION_PROFANITY_WORDS
]


@dataclass(slots=True)
class ModerationDecision:
    """Result of evaluating an incoming message or outgoing response."""

    allowed: bool
    reason: str
    sanitized_text: str


class InputModerationFilter:
    """Filters profanity, non-whitelisted URLs, competitor promos, and spam before LLM."""

    def evaluate(self, text: str) -> ModerationDecision:
        """Evaluate raw chat text in memory without I/O."""
        cleaned = " ".join(text.strip().split())
        if len(cleaned) < config.MODERATION_MIN_MESSAGE_LENGTH:
            return ModerationDecision(allowed=False, reason="too_short", sanitized_text="")
        if len(cleaned) > config.MODERATION_MAX_MESSAGE_LENGTH:
            cleaned = cleaned[: config.MODERATION_MAX_MESSAGE_LENGTH]

        if _REPEATED_CHAR_RE.search(cleaned):
            return ModerationDecision(allowed=False, reason="repeated_char_spam", sanitized_text="")

        lowered = cleaned.lower()
        for phrase in config.MODERATION_COMPETITOR_PHRASES:
            if phrase in lowered:
                return ModerationDecision(allowed=False, reason=f"competitor_promo:{phrase}", sanitized_text="")

        for pattern in _PROFANITY_PATTERNS:
            if pattern.search(cleaned):
                return ModerationDecision(allowed=False, reason="profanity", sanitized_text="")

        for match in _URL_RE.finditer(cleaned):
            raw_url = match.group(0)
            parsed_url = raw_url if raw_url.lower().startswith("http") else f"https://{raw_url}"
            host = (urlparse(parsed_url).hostname or "").lower()
            if not any(host == dom or host.endswith(f".{dom}") for dom in config.MODERATION_WHITELIST_DOMAINS):
                return ModerationDecision(allowed=False, reason=f"untrusted_url:{host}", sanitized_text="")

        return ModerationDecision(allowed=True, reason="ok", sanitized_text=cleaned)

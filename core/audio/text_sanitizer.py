"""Indonesian TTS Text Sanitizer & Pronouncer for natural speech synthesis."""

from __future__ import annotations

import re

from core.scripts import config
_URL_RE = re.compile(r"https?://\S+|www\.\S+", re.IGNORECASE)
_MARKDOWN_RE = re.compile(r"[*_`#~>|]+")
_EMOJI_AND_SYMBOLS_RE = re.compile(
    r"[\U00010000-\U0010ffff]|[\u2600-\u27bf]|[\ud800-\udbff][\udc00-\udfff]",
    flags=re.UNICODE,
)
_MOJIBAKE_SYMBOLS_RE = re.compile(r"[^\x20-\x7E\s.,!?:;'\-\"]+")
_RUPIAH_RE = re.compile(r"\brp\.?\s*([0-9][0-9\.]*)", re.IGNORECASE)
_PERCENT_RE = re.compile(r"(\d+)\s*%")
_UNIT_ML_RE = re.compile(r"\b(\d+)\s*ml\b", re.IGNORECASE)
_UNIT_GR_RE = re.compile(r"\b(\d+)\s*(?:gr|g)\b", re.IGNORECASE)


def _format_rupiah_spoken(match: re.Match[str]) -> str:
    digits = match.group(1).replace(".", "")
    if not digits.isdigit():
        return match.group(0)
    val = int(digits)
    if val >= 1_000_000:
        juta, sisa = divmod(val, 1_000_000)
        ribu = sisa // 1000
        if ribu > 0:
            return f"{juta} juta {ribu} ribu rupiah"
        return f"{juta} juta rupiah"
    if val >= 1000 and val % 1000 == 0:
        return f"{val // 1000} ribu rupiah"
    return f"{val} rupiah"


def sanitize_for_tts(text: str) -> str:
    """Normalize Indonesian prices, units, abbreviations, and symbols before TTS."""
    cleaned = _URL_RE.sub("", text)
    cleaned = _MARKDOWN_RE.sub("", cleaned)
    cleaned = _EMOJI_AND_SYMBOLS_RE.sub("", cleaned)
    cleaned = _MOJIBAKE_SYMBOLS_RE.sub(" ", cleaned)
    cleaned = _RUPIAH_RE.sub(_format_rupiah_spoken, cleaned)
    cleaned = _PERCENT_RE.sub(r"\1 persen", cleaned)
    cleaned = _UNIT_ML_RE.sub(r"\1 mililiter", cleaned)
    cleaned = _UNIT_GR_RE.sub(r"\1 gram", cleaned)
    for token, spoken in config.TTS_PRONUNCIATION_MAP.items():
        cleaned = re.sub(rf"\b{re.escape(token)}\b", spoken, cleaned)
    return " ".join(cleaned.split()).strip()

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


_PHONETIC_CACHE_KEYS: tuple[str, ...] | None = None
_PHONETIC_RE: re.Pattern[str] | None = None
_PHONETIC_LOOKUP: dict[str, str] = {}


def _apply_phonetic_map(text: str) -> str:
    """Replace common English/Japanese livestream loanwords with Indonesian phonetic spelling."""
    global _PHONETIC_CACHE_KEYS, _PHONETIC_RE, _PHONETIC_LOOKUP
    phonetic_map: dict[str, str] = getattr(config, "TTS_PHONETIC_MAP", {})
    if not phonetic_map:
        return text
    keys = tuple(phonetic_map.keys())
    if _PHONETIC_CACHE_KEYS != keys or _PHONETIC_RE is None:
        sorted_keys = sorted(phonetic_map.keys(), key=len, reverse=True)
        pattern = r"\b(" + "|".join(re.escape(k) for k in sorted_keys) + r")\b"
        _PHONETIC_RE = re.compile(pattern, re.IGNORECASE)
        _PHONETIC_LOOKUP = {k.lower(): v for k, v in phonetic_map.items()}
        _PHONETIC_CACHE_KEYS = keys
    return _PHONETIC_RE.sub(lambda m: _PHONETIC_LOOKUP[m.group(0).lower()], text)


def sanitize_for_tts(text: str) -> str:
    """Normalize Indonesian prices, units, abbreviations, loanwords, and symbols before TTS."""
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
    cleaned = _apply_phonetic_map(cleaned)
    return " ".join(cleaned.split()).strip()

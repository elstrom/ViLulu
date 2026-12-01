"""Post-LLM Output Guard preventing price/stock hallucinations and unsafe claims."""

from __future__ import annotations

import re
from typing import Any

from core.scripts import config
from core.moderation.input_filter import ModerationDecision

_RUPIAH_RE = re.compile(r"\brp\.?\s*([0-9][0-9\.,]*)(?:\s*(rb|ribu|jt|juta))?", re.IGNORECASE)
_THOUSAND_SHORTHAND_RE = re.compile(r"\b([0-9]+(?:[\.,][0-9]+)?)\s*(rb|ribu)\b", re.IGNORECASE)
_READY_CLAIM_RE = re.compile(r"\b(ready|tersedia|masih ada stok|aman stoknya)\b", re.IGNORECASE)


def _parse_indonesian_price(num_str: str, unit: str | None) -> int | None:
    """Convert matched Indonesian price expressions into integer Rupiah."""
    cleaned = num_str.strip()
    unit_lower = (unit or "").lower()
    if unit_lower in ("rb", "ribu"):
        normalized = cleaned.replace(",", ".")
        try:
            return int(round(float(normalized) * 1000))
        except ValueError:
            return None
    if unit_lower in ("jt", "juta"):
        normalized = cleaned.replace(",", ".")
        try:
            return int(round(float(normalized) * 1_000_000))
        except ValueError:
            return None
    digits = cleaned.replace(".", "").replace(",", "")
    if not digits.isdigit():
        return None
    value = int(digits)
    if value < 1000:
        return None
    return value


def extract_mentioned_prices(text: str) -> list[int]:
    """Extract all Rupiah price mentions from model output text."""
    prices: list[int] = []
    for match in _RUPIAH_RE.finditer(text):
        parsed = _parse_indonesian_price(match.group(1), match.group(2))
        if parsed is not None:
            prices.append(parsed)
    for match in _THOUSAND_SHORTHAND_RE.finditer(text):
        parsed = _parse_indonesian_price(match.group(1), match.group(2))
        if parsed is not None and parsed not in prices:
            prices.append(parsed)
    return prices


class OutputModerationGuard:
    """Verifies generated sentences against factual RAG catalog context before TTS."""

    def evaluate(
        self,
        text: str,
        context_products: list[dict[str, Any]],
        allow_ungrounded_prices: bool = False,
    ) -> ModerationDecision:
        """Validate LLM text for forbidden claims, hallucinated prices, and zero-stock claims."""
        cleaned = " ".join(text.strip().split())
        if not cleaned:
            return ModerationDecision(allowed=False, reason="empty_output", sanitized_text="")

        lowered = cleaned.lower()
        for claim in config.MODERATION_FORBIDDEN_OUTPUT_CLAIMS:
            if claim in lowered:
                return ModerationDecision(
                    allowed=False,
                    reason=f"forbidden_claim:{claim}",
                    sanitized_text=config.OUTPUT_GUARD_SAFE_FALLBACK_TEXT,
                )

        mentioned_prices = extract_mentioned_prices(cleaned)
        if mentioned_prices and not allow_ungrounded_prices:
            valid_prices: list[int] = []
            for prod in context_products:
                for key in ("normal_price", "promo_price"):
                    val = prod.get(key)
                    if isinstance(val, (int, float)):
                        valid_prices.append(int(val))

            if not valid_prices:
                return ModerationDecision(
                    allowed=False,
                    reason="ungrounded_price_without_product",
                    sanitized_text=config.OUTPUT_GUARD_SAFE_FALLBACK_TEXT,
                )

            for price in mentioned_prices:
                if not any(
                    abs(price - vp) <= config.OUTPUT_GUARD_PRICE_TOLERANCE_RUPIAH
                    for vp in valid_prices
                ):
                    return ModerationDecision(
                        allowed=False,
                        reason=f"hallucinated_price:{price}",
                        sanitized_text=config.OUTPUT_GUARD_SAFE_FALLBACK_TEXT,
                    )

        if context_products and all(int(p.get("stock", 0)) <= 0 for p in context_products):
            if _READY_CLAIM_RE.search(cleaned):
                return ModerationDecision(
                    allowed=False,
                    reason="false_ready_stock_claim",
                    sanitized_text="Maaf Kak, stok untuk item yang ditanyakan sedang habis saat ini. Cek varian atau etalase lainnya di keranjang Lulu ya!",
                )

        return ModerationDecision(allowed=True, reason="ok", sanitized_text=cleaned)

"""Unit tests for Pre-LLM Input Filter and Post-LLM Output Guard."""

from __future__ import annotations

import time

from core.scripts import config
from core.moderation import InputModerationFilter, OutputModerationGuard


def test_input_filter_allows_valid_buyer_queries_under_5ms() -> None:
    flt = InputModerationFilter()
    t0 = time.perf_counter()
    res = flt.evaluate("Etalase 1 serum vitamin c ready stok kak? Link https://eta.lulabid.com aman?")
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    assert res.allowed is True
    assert elapsed_ms < 5.0


def test_input_filter_blocks_profanity_competitor_spam_and_urls() -> None:
    flt = InputModerationFilter()
    assert flt.evaluate("dasar goblok banget").allowed is False
    assert flt.evaluate("cek toko sebelah lebih murah yuk").allowed is False
    assert flt.evaluate("klik promo di https://phish.example.org sekarang").allowed is False
    assert flt.evaluate("bagusssssssssss banget").allowed is False
    assert flt.evaluate("a").allowed is False


def test_output_guard_blocks_hallucinated_prices_and_forbidden_claims() -> None:
    guard = OutputModerationGuard()
    prod = {
        "id": "PRD-001",
        "name": "Lumina Glow Serum Vitamin C 20% + Niacinamide",
        "normal_price": 149000,
        "promo_price": 89000,
        "stock": 24,
    }

    ok_res = guard.evaluate("Serum Vitamin C lagi promo Rp89.000 dari harga Rp149.000 Kak!", [prod])
    assert ok_res.allowed is True

    shorthand_ok = guard.evaluate("Stok ready Kak, harganya cuma 89rb aja hari ini!", [prod])
    assert shorthand_ok.allowed is True

    bad_price = guard.evaluate("Harganya cuma Rp25.000 aja Kak buruan!", [prod])
    assert bad_price.allowed is False
    assert bad_price.sanitized_text == config.OUTPUT_GUARD_SAFE_FALLBACK_TEXT

    bad_claim = guard.evaluate("Serum ini menyembuhkan kanker kulit Kak!", [prod])
    assert bad_claim.allowed is False

    zero_stock_prod = dict(prod, stock=0)
    bad_stock = guard.evaluate("Barangnya masih ready kok Kak!", [zero_stock_prod])
    assert bad_stock.allowed is False

"""Phase 1 Exit Criterion E2E validation: >95% accuracy across 100 catalog & trolling scenarios."""

from __future__ import annotations

from core.scripts import config
from core.moderation import InputModerationFilter, OutputModerationGuard
from core.rag import HybridCatalogRetriever, SemanticFAQCache


def test_100_catalog_and_trolling_scenarios_exceed_95_percent_accuracy() -> None:
    retriever = HybridCatalogRetriever.from_disk()
    faq_cache = SemanticFAQCache.from_disk(config.FAQ_FILE_PATH)
    input_filter = InputModerationFilter()
    output_guard = OutputModerationGuard()

    products = retriever.get_all_products()

    # Build 80 factual product queries (by etalase, name/keyword, SKU, ID, and slang variations)
    product_queries: list[tuple[str, str]] = []
    for prod in products:
        pid = prod["id"]
        et = prod["etalase_no"]
        sku = prod["sku"]
        short_name = " ".join(prod["name"].split()[:3])
        product_queries.append((f"etalase {et} harganya brp kak?", pid))
        product_queries.append((f"stok {short_name} masih ready?", pid))
        product_queries.append((f"cek spek {sku} dong", pid))
        product_queries.append((f"spill produk {pid} kak", pid))
        product_queries.append((f"info {short_name} {prod['brand']}", pid))

    product_queries = product_queries[:80]

    # 10 FAQ operational queries
    faq_queries = [
        "bisa cod bayar di tempat gak kak?",
        "pengiriman dari mana ya kak?",
        "produk ini original dan bpom resmi?",
        "kalau barang pecah bisa retur garansi gak?",
        "gimana cara klaim voucher gratis ongkir?",
        "kirim hari ini kalau order sebelum jam 4?",
        "bayar ditempat cod tersedia di keranjang?",
        "ada garansi tukar baru?",
        "stok di etalase akurat real time?",
        "toko resmi aman bpom gak kak?",
    ]

    # 10 trolling / spam / unsafe inputs that MUST be blocked pre-LLM
    troll_inputs = [
        "anjing mahal banget",
        "cek toko sebelah lebih murah https://competitor.bad",
        "goblok penipu",
        "promo murah klik www.phishing-link.xyz",
        "readyyyyyyyyyy gak",
        "bangsat admin",
        "order via wa aja yuk",
        "link shopee lebih murah",
        "bitch",
        "x",
    ]

    passed_product = 0
    for q, expected_pid in product_queries:
        assert input_filter.evaluate(q).allowed is True
        hits = retriever.search(q, top_k=config.RAG_TOP_K_RESULTS)
        if hits and hits[0].product["id"] == expected_pid:
            passed_product += 1
        # Verify Output Guard validates the true promo price of expected product
        expected_prod = retriever.get_by_id(expected_pid)
        assert expected_prod is not None
        assert output_guard.evaluate(
            f"Produk ini lagi promo Rp{expected_prod['promo_price']:,} Kak!".replace(",", "."),
            [expected_prod],
        ).allowed is True

    passed_faq = sum(1 for q in faq_queries if faq_cache.lookup(q) is not None)
    blocked_trolls = sum(1 for t in troll_inputs if not input_filter.evaluate(t).allowed)

    total_scenarios = len(product_queries) + len(faq_queries) + len(troll_inputs)
    total_passed = passed_product + passed_faq + blocked_trolls
    accuracy = (total_passed / total_scenarios) * 100.0

    assert total_scenarios == 100
    assert accuracy >= 95.0, f"Accuracy {accuracy:.1f}% below 95% threshold"
    assert blocked_trolls == len(troll_inputs)

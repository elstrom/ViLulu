"""Unit tests for In-Memory Hybrid RAG, Semantic FAQ Cache, and Catalog RAM Sync."""

from __future__ import annotations

import time

from core.scripts import config
from core.rag import HybridCatalogRetriever, SemanticFAQCache


def test_hybrid_rag_exact_and_semantic_search_under_80ms() -> None:
    retriever = HybridCatalogRetriever.from_disk()
    assert len(retriever.get_all_products()) >= 15

    t0 = time.perf_counter()
    hits_et = retriever.search("etalase 1 harganya brp kak?", top_k=3)
    hits_sem = retriever.search("sunscreen buat kulit berminyak", top_k=3)
    hits_id = retriever.search("cek detail PRD-009 dong", top_k=3)
    elapsed_ms = (time.perf_counter() - t0) * 1000.0

    assert hits_et and hits_et[0].product["id"] == "PRD-001"
    assert hits_et[0].match_reason == "exact_etalase"
    assert hits_sem and hits_sem[0].product["id"] == "PRD-002"
    assert hits_id and hits_id[0].product["id"] == "PRD-009"
    assert hits_id[0].match_reason == "exact_id"
    assert elapsed_ms < 80.0


def test_semantic_faq_cache_matches_operational_questions() -> None:
    faq = SemanticFAQCache.from_disk(config.FAQ_FILE_PATH)
    cod_hit = faq.lookup("Kak apakah bisa bayar ditempat COD?")
    ship_hit = faq.lookup("Pengiriman dari mana dan dikirim kapan?")
    assert cod_hit is not None and cod_hit.faq["id"] == "FAQ-001"
    assert ship_hit is not None and ship_hit.faq["id"] == "FAQ-002"

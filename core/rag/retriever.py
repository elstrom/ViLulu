"""In-Memory Hybrid RAG retriever (< 80 ms latency) combining exact SKU/etalase + vector cosine."""

from __future__ import annotations

import re
from typing import Any

import numpy as np
from sklearn.metrics.pairwise import cosine_similarity

from core.scripts import config
from core.rag.ingest import HybridCatalogIndex, build_hybrid_index, load_or_build_index
from core.rag.schemas import ProductSchema, SearchHit
from core.telemetry.logger import get_logger

_log = get_logger("rag.retriever")
_ETALASE_RE = re.compile(r"\b(?:etalase|et|no|nomor)\s*#?\s*(\d{1,3})\b", re.IGNORECASE)
_PRODUCT_ID_RE = re.compile(r"\b(PRD-\d{3,})\b", re.IGNORECASE)


class HybridCatalogRetriever:
    """Fast thread-safe RAM catalog mirror and hybrid search engine."""

    def __init__(self, index: HybridCatalogIndex) -> None:
        self._index = index

    @classmethod
    def from_disk(cls) -> HybridCatalogRetriever:
        """Instantiate retriever from configured catalog and vector store paths."""
        idx = load_or_build_index(config.CATALOG_FILE_PATH, config.VECTOR_INDEX_FILE_PATH)
        _log.info("Loaded HybridCatalogRetriever with %d products in RAM", len(idx.products))
        return cls(idx)

    def refresh_from_products(self, products_raw: list[dict[str, Any]]) -> int:
        """Atomically rebuild the RAM index from updated product dictionaries."""
        validated = [ProductSchema.model_validate(item) for item in products_raw]
        self._index = build_hybrid_index(validated)
        _log.info("Refreshed HybridCatalogRetriever in RAM (%d products)", len(validated))
        return len(validated)

    def get_all_products(self) -> list[dict[str, Any]]:
        """Return all product dicts currently mirrored in RAM."""
        return [p.model_dump() for p in self._index.products]

    def get_by_id(self, product_id: str) -> dict[str, Any] | None:
        """Direct O(1) lookup by product ID (case-insensitive)."""
        return self._index.products_by_id.get(product_id.strip().upper())

    def get_by_etalase(self, etalase_no: int) -> dict[str, Any] | None:
        """Direct O(1) lookup by etalase number."""
        return self._index.products_by_etalase.get(int(etalase_no))

    def search(self, query: str, top_k: int) -> list[SearchHit]:
        """Run hybrid exact + word/char-ngram cosine search purely in RAM."""
        clean_q = query.strip()
        if not clean_q or not self._index.products:
            return []

        q_lower = clean_q.lower()
        q_word = self._index.word_vectorizer.transform([q_lower])
        q_char = self._index.char_vectorizer.transform([q_lower])

        word_scores = cosine_similarity(q_word, self._index.word_matrix).ravel()
        char_scores = cosine_similarity(q_char, self._index.char_matrix).ravel()
        hybrid_scores = (
            config.RAG_WORD_WEIGHT * word_scores + config.RAG_CHAR_NGRAM_WEIGHT * char_scores
        )

        # Deterministic exact boosts for PRD-ID, SKU, and etalase number
        explicit_ids = {m.upper() for m in _PRODUCT_ID_RE.findall(clean_q)}
        explicit_etalase = {int(m) for m in _ETALASE_RE.findall(clean_q)}

        reasons: list[str] = ["semantic"] * len(self._index.products)
        for i, prod in enumerate(self._index.products):
            if prod.id.upper() in explicit_ids:
                hybrid_scores[i] += config.RAG_EXACT_MATCH_BOOST
                reasons[i] = "exact_id"
            elif prod.sku.lower() in q_lower:
                hybrid_scores[i] += config.RAG_EXACT_MATCH_BOOST
                reasons[i] = "exact_sku"
            elif prod.etalase_no in explicit_etalase:
                hybrid_scores[i] += config.RAG_EXACT_MATCH_BOOST
                reasons[i] = "exact_etalase"

        ranked_indices = np.argsort(-hybrid_scores, kind="mergesort")
        hits: list[SearchHit] = []
        for idx_pos in ranked_indices[:top_k]:
            score = float(hybrid_scores[idx_pos])
            if score < config.RAG_MIN_SCORE_THRESHOLD:
                continue
            prod_dict = self._index.products[idx_pos].model_dump()
            hits.append(SearchHit(product=prod_dict, score=round(score, 4), match_reason=reasons[idx_pos]))
        return hits

    def get_available_series(self) -> list[str]:
        """Return unique clean series titles available in current catalog."""
        series_set = set()
        for p in self._index.products:
            s = p.specs.get("seri") or p.category or ""
            if s:
                series_set.add(s.strip())
        return sorted(series_set)

    def format_context_block(self, hits: list[SearchHit]) -> str:
        """Format retrieved products into a concise factual RAG prompt section."""
        series_list = self.get_available_series()
        series_str = ", ".join(series_list) if series_list else "Belum ada seri terdaftar"
        header = f"DAFTAR SERI KUJI YANG ADA DI TOKO SAAT INI: [{series_str}]\n(Jika penonton menanyakan seri lain di luar daftar ini, katakan dengan jelas bahwa seri tersebut belum ada/belum masuk).\n"
        if not hits:
            return header + "Detail produk spesifik: Tidak ada produk spesifik yang cocok untuk kata kunci ini."
        lines = [header + "PRODUK / HADIAH TERKAIT:"]
        for hit in hits:
            prod = ProductSchema.model_validate(hit.product)
            lines.append(f"- {prod.to_prompt_summary()}")
        return "\n".join(lines)

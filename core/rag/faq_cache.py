"""Layer 3 Cache: Semantic FAQ Cache for frequent operational buyer questions."""

from __future__ import annotations

from pathlib import Path

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from core.scripts import config
from core.rag.ingest import load_faq_items
from core.rag.schemas import FAQHit, FAQItemSchema
from core.telemetry.logger import get_logger

_log = get_logger("rag.faq_cache")


class SemanticFAQCache:
    """In-memory FAQ matcher using deterministic TF-IDF cosine + keyword boost."""

    def __init__(self, items: list[FAQItemSchema]) -> None:
        self._items = items
        corpus = [item.to_searchable_text() for item in items] or ["empty"]
        self._vectorizer = TfidfVectorizer(
            lowercase=True,
            analyzer="char_wb",
            ngram_range=config.RAG_CHAR_NGRAM_RANGE,
        )
        self._matrix = self._vectorizer.fit_transform(corpus)

    @classmethod
    def from_disk(cls, path: Path) -> SemanticFAQCache:
        items = load_faq_items(path)
        _log.info("Loaded %d FAQ items into SemanticFAQCache", len(items))
        return cls(items)

    def lookup(self, query: str) -> FAQHit | None:
        """Return an FAQHit if similarity exceeds configured FAQ cache threshold."""
        clean = query.strip().lower()
        if not clean or not self._items:
            return None

        q_vec = self._vectorizer.transform([clean])
        scores = cosine_similarity(q_vec, self._matrix).ravel()

        # Boost exact keyword hit so short questions like 'bisa cod?' hit deterministically
        for i, item in enumerate(self._items):
            if any(kw in clean for kw in item.keywords):
                scores[i] = min(1.0, float(scores[i]) + 0.45)

        best_idx = int(np.argmax(scores))
        best_score = float(scores[best_idx])
        if best_score < config.FAQ_CACHE_SIMILARITY_THRESHOLD:
            return None

        faq_dict = self._items[best_idx].model_dump()
        return FAQHit(
            faq=faq_dict,
            score=round(best_score, 4),
            is_direct_answer=best_score >= config.FAQ_CACHE_DIRECT_THRESHOLD,
        )

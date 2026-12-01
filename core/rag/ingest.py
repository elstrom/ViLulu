"""Catalog & FAQ ingestion and deterministic in-memory vector index builder."""

from __future__ import annotations

import json
import pickle
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from scipy.sparse import csr_matrix
from sklearn.feature_extraction.text import TfidfVectorizer

from core.scripts import config
from core.rag.schemas import FAQItemSchema, ProductSchema
from core.telemetry.logger import get_logger

_log = get_logger("rag.ingest")


@dataclass
class HybridCatalogIndex:
    """In-memory hybrid index holding product dicts plus word & char TF-IDF matrices."""

    products: list[ProductSchema]
    products_by_id: dict[str, dict[str, Any]]
    products_by_etalase: dict[int, dict[str, Any]]
    word_vectorizer: TfidfVectorizer
    word_matrix: csr_matrix
    char_vectorizer: TfidfVectorizer
    char_matrix: csr_matrix


def load_catalog_products(path: Path) -> list[ProductSchema]:
    """Read and validate product catalog JSON from disk."""
    raw = json.loads(path.read_text(encoding="utf-8"))
    return [ProductSchema.model_validate(item) for item in raw]


def load_faq_items(path: Path) -> list[FAQItemSchema]:
    """Read and validate FAQ JSON from disk."""
    raw = json.loads(path.read_text(encoding="utf-8"))
    return [FAQItemSchema.model_validate(item) for item in raw]


def build_hybrid_index(products: list[ProductSchema]) -> HybridCatalogIndex:
    """Build deterministic word + char-ngram TF-IDF matrices in RAM."""
    corpus = [p.to_searchable_text() for p in products]
    if not corpus:
        corpus = ["empty"]

    word_vec = TfidfVectorizer(lowercase=True, ngram_range=(1, 2), token_pattern=r"(?u)\b\w+\b")
    word_mat = word_vec.fit_transform(corpus)

    char_vec = TfidfVectorizer(
        lowercase=True,
        analyzer="char_wb",
        ngram_range=config.RAG_CHAR_NGRAM_RANGE,
    )
    char_mat = char_vec.fit_transform(corpus)

    by_id: dict[str, dict[str, Any]] = {}
    by_etalase: dict[int, dict[str, Any]] = {}
    for prod in products:
        as_dict = prod.model_dump()
        by_id[prod.id.upper()] = as_dict
        by_etalase[prod.etalase_no] = as_dict

    return HybridCatalogIndex(
        products=products,
        products_by_id=by_id,
        products_by_etalase=by_etalase,
        word_vectorizer=word_vec,
        word_matrix=word_mat,
        char_vectorizer=char_vec,
        char_matrix=char_mat,
    )


def save_hybrid_index(index: HybridCatalogIndex, target_path: Path) -> None:
    """Persist built hybrid catalog index so pre-seeded startups are instant."""
    target_path.parent.mkdir(parents=True, exist_ok=True)
    with target_path.open("wb") as handle:
        pickle.dump(index, handle)
    _log.info("Saved hybrid catalog index (%d products) to %s", len(index.products), target_path)


def load_or_build_index(catalog_path: Path, index_path: Path) -> HybridCatalogIndex:
    """Load persisted index if newer than catalog JSON, otherwise rebuild in RAM."""
    if index_path.exists() and catalog_path.exists():
        if index_path.stat().st_mtime >= catalog_path.stat().st_mtime:
            try:
                with index_path.open("rb") as handle:
                    loaded = pickle.load(handle)
                if isinstance(loaded, HybridCatalogIndex):
                    return loaded
            except (OSError, pickle.PickleError, EOFError) as exc:
                _log.warning("Cached index unreadable (%s); rebuilding from %s", exc, catalog_path)
    products = load_catalog_products(catalog_path)
    index = build_hybrid_index(products)
    save_hybrid_index(index, index_path)
    return index

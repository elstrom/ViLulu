"""Catalog & FAQ ingestion and deterministic in-memory vector index builder."""

from __future__ import annotations

import json
import pickle
import sqlite3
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


def load_products_from_sqlite(db_path: Path | None = None) -> list[ProductSchema]:
    """Read and validate product catalog rows from SQLite vilulu.db."""
    target = db_path or config.CATALOG_DB_PATH
    if not target.exists():
        return []
    conn = sqlite3.connect(str(target))
    conn.row_factory = sqlite3.Row
    try:
        rows = conn.execute("SELECT * FROM products ORDER BY etalase_no ASC, id ASC").fetchall()
    finally:
        conn.close()
    items: list[ProductSchema] = []
    for r in rows:
        d = dict(r)
        variants = d.get("variants")
        if isinstance(variants, str):
            try:
                variants = json.loads(variants)
            except ValueError:
                variants = [variants] if variants else []
        specs = d.get("specs")
        if isinstance(specs, str):
            try:
                specs = json.loads(specs)
            except ValueError:
                specs = {}
        items.append(
            ProductSchema.model_validate(
                {
                    "id": str(d.get("id") or ""),
                    "sku": str(d.get("sku") or ""),
                    "etalase_no": int(d.get("etalase_no") or 0),
                    "name": str(d.get("name") or ""),
                    "brand": str(d.get("brand") or ""),
                    "category": str(d.get("category") or ""),
                    "variants": variants or [],
                    "normal_price": int(d.get("normal_price") if d.get("normal_price") is not None else (d.get("price") or 0)),
                    "promo_price": int(d.get("promo_price") or 0),
                    "discount_percent": int(d.get("discount_percent") or 0),
                    "stock": int(d.get("stock") or 0),
                    "promo_tag": str(d.get("promo_tag") or ""),
                    "pitch_highlight": str(d.get("pitch_highlight") or d.get("description") or ""),
                    "specs": specs or {},
                    "image_url": str(d.get("image_url") or ""),
                }
            )
        )
    return items


def load_faqs_from_sqlite(db_path: Path | None = None) -> list[FAQItemSchema]:
    """Read and validate FAQ rows from SQLite vilulu.db."""
    target = db_path or config.CATALOG_DB_PATH
    if not target.exists():
        return []
    conn = sqlite3.connect(str(target))
    conn.row_factory = sqlite3.Row
    try:
        rows = conn.execute("SELECT * FROM faqs ORDER BY id ASC").fetchall()
    finally:
        conn.close()
    items: list[FAQItemSchema] = []
    for r in rows:
        d = dict(r)
        kw_raw = d.get("keywords") or ""
        if isinstance(kw_raw, list):
            keywords = [str(k).strip().lower() for k in kw_raw if str(k).strip()]
        else:
            keywords = [k.strip().lower() for k in str(kw_raw).split(",") if k.strip()]
        items.append(
            FAQItemSchema.model_validate(
                {
                    "id": str(d.get("external_id") or d.get("id") or ""),
                    "question": str(d.get("question") or ""),
                    "keywords": keywords,
                    "answer": str(d.get("answer") or ""),
                }
            )
        )
    return items


def save_products_to_sqlite(products: list[dict[str, Any]], db_path: Path | None = None) -> int:
    """Replace the products table in vilulu.db with the given product dicts."""
    target = db_path or config.CATALOG_DB_PATH
    target.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(target))
    try:
        cols = [r[1] for r in conn.execute("PRAGMA table_info(products)").fetchall()]
        conn.execute("DELETE FROM products")
        saved = 0
        for item in products:
            data = {c: item[c] for c in cols if c in item}
            for key in ("variants", "specs"):
                if key in data and not isinstance(data[key], str):
                    data[key] = json.dumps(data[key], ensure_ascii=False)
            if not data.get("id"):
                continue
            keys = list(data.keys())
            sql = "INSERT INTO products (" + ",".join(keys) + ") VALUES (" + ",".join("?" for _ in keys) + ")"
            conn.execute(sql, [data[k] for k in keys])
            saved += 1
        try:
            conn.execute("INSERT INTO products_fts(products_fts) VALUES('rebuild')")
        except sqlite3.Error:
            pass
        conn.commit()
        return saved
    finally:
        conn.close()


def load_catalog_products(path: Path) -> list[ProductSchema]:
    """Read and validate product catalog from JSON or fallback to SQLite vilulu.db."""
    if path.exists():
        raw = json.loads(path.read_text(encoding="utf-8"))
        return [ProductSchema.model_validate(item) for item in raw]
    return load_products_from_sqlite()


def load_faq_items(path: Path) -> list[FAQItemSchema]:
    """Read and validate FAQ items from JSON or fallback to SQLite vilulu.db."""
    if path.exists():
        raw = json.loads(path.read_text(encoding="utf-8"))
        return [FAQItemSchema.model_validate(item) for item in raw]
    return load_faqs_from_sqlite()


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
    """Load persisted index if newer than source catalog/DB, otherwise rebuild in RAM."""
    source_path = catalog_path if catalog_path.exists() else config.CATALOG_DB_PATH
    if index_path.exists() and source_path.exists():
        if index_path.stat().st_mtime >= source_path.stat().st_mtime:
            try:
                with index_path.open("rb") as handle:
                    loaded = pickle.load(handle)
                if isinstance(loaded, HybridCatalogIndex):
                    return loaded
            except (OSError, pickle.PickleError, EOFError) as exc:
                _log.warning("Cached index unreadable (%s); rebuilding from %s", exc, source_path)
    products = load_catalog_products(catalog_path)
    index = build_hybrid_index(products)
    save_hybrid_index(index, index_path)
    return index
"""Build and verify the deterministic Hybrid RAG vector index from catalog JSON."""

from __future__ import annotations

import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.scripts import config
from core.rag import HybridCatalogRetriever, build_hybrid_index, load_catalog_products, save_hybrid_index


def main() -> int:
    t0 = time.perf_counter()
    products = load_catalog_products(config.CATALOG_FILE_PATH)
    index = build_hybrid_index(products)
    save_hybrid_index(index, config.VECTOR_INDEX_FILE_PATH)
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    print(f"Indexed {len(products)} products in {elapsed_ms:.2f} ms -> {config.VECTOR_INDEX_FILE_PATH}")

    retriever = HybridCatalogRetriever(index)
    sample_queries = [
        "etalase 1 harganya brp?",
        "sunscreen buat kulit berminyak",
        "earbuds tws baterai awet",
        "PRD-005 cardigan krem",
    ]
    for q in sample_queries:
        qt0 = time.perf_counter()
        hits = retriever.search(q, top_k=2)
        qms = (time.perf_counter() - qt0) * 1000.0
        top_name = hits[0].product["name"] if hits else "NONE"
        top_score = hits[0].score if hits else 0.0
        print(f"  Query '{q}' -> {top_name} (score={top_score}, {qms:.2f} ms)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

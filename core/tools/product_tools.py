"""Internal RAM catalog and stock verification tool executors."""

from __future__ import annotations

from typing import Any

import httpx

from core.scripts import config
from core.engine.circuit_breaker import CircuitBreaker, CircuitOpenError
from core.rag.retriever import HybridCatalogRetriever
from core.telemetry.logger import get_logger

_log = get_logger("tools.product")


class ProductToolbox:
    """Provides search_products, get_product_detail, and check_stock native tools."""

    def __init__(self, retriever: HybridCatalogRetriever) -> None:
        self._retriever = retriever
        self._stock_breaker = CircuitBreaker("check_stock_api")

    async def search_products(self, args: dict[str, Any]) -> dict[str, Any]:
        """Search products in RAM hybrid index."""
        query = str(args.get("query", "")).strip()
        hits = self._retriever.search(query, top_k=config.RAG_TOP_K_RESULTS)
        return {
            "query": query,
            "count": len(hits),
            "products": [h.product for h in hits],
        }

    async def get_product_detail(self, args: dict[str, Any]) -> dict[str, Any]:
        """Fetch complete factual details for one product ID."""
        product_id = str(args.get("product_id", "")).strip().upper()
        product = self._retriever.get_by_id(product_id)
        if product is None:
            return {"found": False, "product_id": product_id, "error": "Produk tidak ditemukan di katalog."}
        return {"found": True, "product": product}

    async def check_stock(self, args: dict[str, Any]) -> dict[str, Any]:
        """Verify current stock from RAM mirror and optional live webhook when low."""
        product_id = str(args.get("product_id", "")).strip().upper()
        product = self._retriever.get_by_id(product_id)
        if product is None:
            return {"found": False, "product_id": product_id, "available": False, "stock": 0}

        stock = int(product["stock"])
        source = "ram_mirror"
        if stock <= config.RAG_LOW_STOCK_LIVE_CHECK_THRESHOLD and config.ECOMMERCE_WEBHOOK_CATALOG_URL:
            async def _fetch_live() -> dict[str, Any]:
                async with httpx.AsyncClient(timeout=config.CHECK_STOCK_API_TIMEOUT_SECONDS) as client:
                    resp = await client.get(f"{config.ECOMMERCE_WEBHOOK_CATALOG_URL}/{product_id}")
                    resp.raise_for_status()
                    return resp.json()

            try:
                live = await self._stock_breaker.execute(_fetch_live, config.CHECK_STOCK_API_TIMEOUT_SECONDS)
                if "stock" in live:
                    stock = int(live["stock"])
                    product["stock"] = stock
                    source = "live_api"
            except (CircuitOpenError, TimeoutError, httpx.HTTPError, ValueError) as exc:
                _log.warning("Live check_stock fallback to RAM mirror for %s: %s", product_id, exc)

        return {
            "found": True,
            "product_id": product_id,
            "name": product["name"],
            "stock": stock,
            "available": stock > 0,
            "promo_price": product["promo_price"],
            "source": source,
            "product": product,
        }

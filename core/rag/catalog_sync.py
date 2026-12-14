"""Layer 1 Cache: Background Catalog RAM Mirror synchronization service."""

from __future__ import annotations

import asyncio
import json
from typing import Any

import httpx

from core.scripts import config
from core.rag.ingest import load_products_from_sqlite
from core.rag.retriever import HybridCatalogRetriever
from core.telemetry.logger import get_logger

_log = get_logger("rag.catalog_sync")


class CatalogSyncService:
    """Periodically syncs catalog SQLite/JSON or remote webhook mirror into RAM without blocking chat."""

    def __init__(self, retriever: HybridCatalogRetriever) -> None:
        self._retriever = retriever
        source_path = config.CATALOG_FILE_PATH if config.CATALOG_FILE_PATH.exists() else config.CATALOG_DB_PATH
        self._last_mtime: float = source_path.stat().st_mtime if source_path.exists() else 0.0
        self._running: bool = False
        self._task: asyncio.Task[None] | None = None

    async def sync_once(self) -> bool:
        """Check local catalog/DB mtime or configured webhook URL and refresh RAM if updated."""
        updated = False
        if config.ECOMMERCE_WEBHOOK_CATALOG_URL:
            try:
                async with httpx.AsyncClient(timeout=config.CHECK_STOCK_API_TIMEOUT_SECONDS) as client:
                    resp = await client.get(config.ECOMMERCE_WEBHOOK_CATALOG_URL)
                    resp.raise_for_status()
                    payload = resp.json()
                    if isinstance(payload, list) and payload:
                        self._retriever.refresh_from_products(payload)
                        updated = True
            except (httpx.HTTPError, ValueError) as exc:
                _log.warning("Remote catalog sync failed: %s", exc)

        if config.CATALOG_FILE_PATH.exists():
            current_mtime = config.CATALOG_FILE_PATH.stat().st_mtime
            if current_mtime > self._last_mtime:
                raw = json.loads(config.CATALOG_FILE_PATH.read_text(encoding="utf-8"))
                self._retriever.refresh_from_products(raw)
                self._last_mtime = current_mtime
                updated = True
        elif config.CATALOG_DB_PATH.exists():
            current_mtime = config.CATALOG_DB_PATH.stat().st_mtime
            if current_mtime > self._last_mtime:
                products = [p.model_dump() for p in load_products_from_sqlite(config.CATALOG_DB_PATH)]
                self._retriever.refresh_from_products(products)
                self._last_mtime = current_mtime
                updated = True
        return updated

    def apply_webhook_payload(self, products_payload: list[dict[str, Any]]) -> int:
        """Synchronously apply an incoming webhook stock/price update to the RAM mirror."""
        count = self._retriever.refresh_from_products(products_payload)
        if config.CATALOG_DIR.exists():
            config.CATALOG_FILE_PATH.write_text(
                json.dumps(products_payload, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            self._last_mtime = config.CATALOG_FILE_PATH.stat().st_mtime
        return count

    async def _loop(self) -> None:
        while self._running:
            await asyncio.sleep(config.RAG_CATALOG_SYNC_INTERVAL_SECONDS)
            if not self._running:
                break
            await self.sync_once()

    def start(self) -> None:
        """Launch background periodic catalog synchronization task."""
        if not self._running:
            self._running = True
            self._task = asyncio.create_task(self._loop(), name="catalog_sync")

    async def stop(self) -> None:
        """Cancel and await background sync task cleanly."""
        self._running = False
        if self._task is not None:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None
"""Resilient external tool executors (web_search & search_anime)."""

from __future__ import annotations

import asyncio
from typing import Any

import httpx
from duckduckgo_search import DDGS

from core.scripts import config
from core.engine.circuit_breaker import CircuitBreaker, CircuitOpenError
from core.telemetry.logger import get_logger

_log = get_logger("tools.external")


class ExternalToolbox:
    """Executes web_search and search_anime with circuit breakers."""

    def __init__(self) -> None:
        self._search_breaker = CircuitBreaker("web_search")
        self._anime_breaker = CircuitBreaker("search_anime")

    async def web_search(self, args: dict[str, Any]) -> dict[str, Any]:
        """Search public web info via DuckDuckGo under strict timeout and circuit breaker."""
        query = str(args.get("query", "")).strip()
        if not query:
            return {"ok": False, "results": [], "error": "Empty query"}

        def _sync_search() -> list[dict[str, Any]]:
            with DDGS() as ddgs:
                return list(ddgs.text(query, max_results=config.EXTERNAL_WEB_SEARCH_MAX_RESULTS))

        try:
            raw = await self._search_breaker.execute(
                lambda: asyncio.to_thread(_sync_search),
                config.EXTERNAL_WEB_SEARCH_TIMEOUT_SECONDS,
            )
            results = [
                {
                    "title": item.get("title", ""),
                    "snippet": item.get("body", ""),
                    "url": item.get("href", ""),
                }
                for item in raw
            ]
            return {"ok": True, "query": query, "results": results}
        except (CircuitOpenError, TimeoutError, Exception) as exc:
            _log.warning("web_search guarded failure for '%s': %s", query, exc)
            return {
                "ok": False,
                "query": query,
                "results": [],
                "error": "Pencarian eksternal sedang padat, silakan jawab menggunakan data katalog lokal.",
            }

    async def search_anime(self, args: dict[str, Any]) -> dict[str, Any]:
        """Search anime metadata (title, synopsis, episodes, score, genres) via AniList GraphQL API."""
        query = str(args.get("query", "")).strip()
        if not query:
            return {"ok": False, "results": [], "error": "Empty query"}

        gql = (
            "query ($search: String, $perPage: Int) { "
            "Page(page: 1, perPage: $perPage) { "
            "media(search: $search, type: ANIME) { "
            "title { romaji english native } "
            "episodes averageScore status genres "
            "description(asHtml: false) "
            "} } }"
        )

        async def _do_anilist() -> dict[str, Any]:
            async with httpx.AsyncClient(timeout=config.ANIME_API_TIMEOUT_SECONDS) as client:
                resp = await client.post(
                    config.ANIME_API_BASE_URL,
                    json={"query": gql, "variables": {"search": query, "perPage": config.ANIME_MAX_RESULTS}},
                )
                resp.raise_for_status()
                payload = resp.json()
                items = ((payload.get("data") or {}).get("Page") or {}).get("media") or []
                results = [
                    {
                        "title": (item.get("title") or {}).get("romaji") or (item.get("title") or {}).get("english") or "",
                        "title_native": (item.get("title") or {}).get("native") or "",
                        "episodes": item.get("episodes"),
                        "score": item.get("averageScore"),
                        "status": item.get("status", ""),
                        "genres": item.get("genres") or [],
                        "synopsis": (item.get("description") or "")[:400],
                    }
                    for item in items
                ]
                return {"ok": True, "query": query, "results": results}

        try:
            return await self._anime_breaker.execute(_do_anilist, config.ANIME_API_TIMEOUT_SECONDS)
        except (CircuitOpenError, TimeoutError, httpx.HTTPError, ValueError) as exc:
            _log.warning("search_anime guarded failure for '%s': %s", query, exc)
            return {"ok": False, "query": query, "results": [], "error": str(exc)}
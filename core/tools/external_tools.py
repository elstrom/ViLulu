"""Resilient external tool executors (web_search & whitelisted curl_request)."""

from __future__ import annotations

import asyncio
from typing import Any
from urllib.parse import urlparse

import httpx
from duckduckgo_search import DDGS

from core.scripts import config
from core.engine.circuit_breaker import CircuitBreaker, CircuitOpenError
from core.telemetry.logger import get_logger

_log = get_logger("tools.external")


class ExternalToolbox:
    """Executes web_search and whitelisted HTTP curl_request with circuit breakers."""

    def __init__(self) -> None:
        self._search_breaker = CircuitBreaker("web_search")
        self._curl_breaker = CircuitBreaker("curl_request")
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

    @staticmethod
    def _is_whitelisted(url: str) -> bool:
        host = (urlparse(url).hostname or "").lower()
        return any(
            host == dom or host.endswith(f".{dom}")
            for dom in config.EXTERNAL_CURL_WHITELIST_DOMAINS
        )

    async def curl_request(self, args: dict[str, Any]) -> dict[str, Any]:
        """Call an internal e-commerce API strictly restricted to whitelisted domains."""
        url = str(args.get("url", "")).strip()
        method = str(args.get("method", "GET")).upper()
        headers = args.get("headers") or {}
        payload = args.get("payload")

        if not self._is_whitelisted(url):
            _log.warning("Blocked non-whitelisted curl_request URL: %s", url)
            return {"ok": False, "error": f"URL host is not in EXTERNAL_CURL_WHITELIST_DOMAINS: {url}"}

        async def _do_http() -> dict[str, Any]:
            async with httpx.AsyncClient(timeout=config.EXTERNAL_CURL_TIMEOUT_SECONDS) as client:
                resp = await client.request(method=method, url=url, headers=headers, json=payload)
                resp.raise_for_status()
                content_type = resp.headers.get("content-type", "")
                body: Any = resp.json() if "json" in content_type else resp.text[:1000]
                return {"ok": True, "status_code": resp.status_code, "body": body}

        try:
            return await self._curl_breaker.execute(_do_http, config.EXTERNAL_CURL_TIMEOUT_SECONDS)
        except (CircuitOpenError, TimeoutError, httpx.HTTPError, ValueError) as exc:
            _log.warning("curl_request guarded failure for %s %s: %s", method, url, exc)
            return {"ok": False, "error": str(exc)}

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

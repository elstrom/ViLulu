"""TikTok Live pure-text chat, non-chat events (Gift/Follow/Share/Like Burst), and archival."""

from __future__ import annotations

import asyncio
import re
from typing import Any

import httpx

from core.scripts import config
from core.engine.events import ChatEvent
from core.stream_bridge.base import ChatEventCallback, StreamBridgeBase
from core.telemetry.logger import get_logger
from core.telemetry.session_logger import SessionFileLogger

_log = get_logger("stream_bridge.tiktok")
_ROOM_ID_RE = re.compile(r'"roomId":"(\d+)"')


class TikTokChatBridge(StreamBridgeBase):
    """TikTok Live listener handling chat, gift, follow, share, like burst, and rate-limit backoff."""

    platform_name = "tiktok"

    def __init__(
        self,
        on_event: ChatEventCallback,
        session_logger: SessionFileLogger | None = None,
    ) -> None:
        super().__init__(on_event)
        self._room_id: str | None = None
        self._session_logger = session_logger
        self._like_accumulator: int = 0
        self._seq: int = 0

    async def _resolve_room_id(self, client: httpx.AsyncClient, unique_id: str) -> str:
        handle = unique_id.lstrip("@")
        resp = await client.get(
            f"https://www.tiktok.com/@{handle}/live",
            headers={"User-Agent": "Mozilla/5.0"},
            follow_redirects=True,
        )
        if resp.status_code == 429:
            _log.warning("TikTok rate-limited (HTTP 429); backing off %.1fs", config.TIKTOK_RATE_LIMIT_BACKOFF_SECONDS)
            await asyncio.sleep(config.TIKTOK_RATE_LIMIT_BACKOFF_SECONDS)
            raise RuntimeError("TikTok HTTP 429 rate-limit")
        resp.raise_for_status()
        match = _ROOM_ID_RE.search(resp.text)
        if not match:
            raise RuntimeError(f"Unable to locate active TikTok roomId for @{handle}")
        return match.group(1)

    async def _run_session(self) -> None:
        unique_id = config.TIKTOK_UNIQUE_ID.strip()
        if not unique_id:
            _log.info("TikTok bridge idle (TIKTOK_UNIQUE_ID not configured)")
            while self._running:
                await asyncio.sleep(5.0)
            return

        async with httpx.AsyncClient(timeout=config.OLLAMA_READ_TIMEOUT_SECONDS) as client:
            self._room_id = await self._resolve_room_id(client, unique_id)
            _log.info("Resolved TikTok room_id=%s for %s", self._room_id, unique_id)
            while self._running:
                await asyncio.sleep(config.TIKTOK_POLL_INTERVAL_SECONDS)

    async def handle_tiktok_event(
        self,
        event_type: str,
        user_id: str,
        username: str,
        text: str = "",
        gift_name: str = "",
        gift_count: int = 1,
        like_count: int = 1,
    ) -> dict[str, Any]:
        """Normalize, archive, and forward TikTok chat/gift/follow/share/like-burst events."""
        self._seq += 1
        raw_record = {
            "seq": self._seq,
            "event_type": event_type,
            "user_id": user_id,
            "username": username,
            "text": text,
            "gift_name": gift_name,
            "gift_count": gift_count,
            "like_count": like_count,
        }
        if self._session_logger is not None:
            self._session_logger.log_tiktok_event(raw_record)

        normalized_text = text.strip()
        if event_type == "gift":
            normalized_text = f"Terima kasih gift {gift_count}x {gift_name or 'spesial'} dari {username}!"
        elif event_type == "follow":
            normalized_text = f"{username} baru saja follow toko Lulu!"
        elif event_type == "share":
            normalized_text = f"{username} membagikan live stream Lulu!"
        elif event_type == "like":
            self._like_accumulator += max(1, like_count)
            if self._like_accumulator < config.TIKTOK_LIKE_BURST_THRESHOLD:
                return {"forwarded": False, "reason": "like_accumulating", "accumulated": self._like_accumulator}
            burst_total = self._like_accumulator
            self._like_accumulator = 0
            normalized_text = f"Wah terima kasih {burst_total} tap-tap like dari penonton dan {username}!"

        await self._emit(
            ChatEvent(
                event_id=f"tt_{self._seq}",
                platform="tiktok",
                user_id=user_id,
                username=username,
                text=normalized_text,
                event_type=event_type,
            )
        )
        return {"forwarded": True, "event_type": event_type, "text": normalized_text}

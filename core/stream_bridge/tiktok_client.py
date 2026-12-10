"""TikTok Live bridge: membaca chat, gift, follow, share, dan like dari TikTokLive."""

from __future__ import annotations

import asyncio
from typing import Any

from TikTokLive import TikTokLiveClient
from TikTokLive.events.custom_events import FollowEvent, ShareEvent
from TikTokLive.events.proto_events import CommentEvent, GiftEvent, LikeEvent

from core.scripts import config
from core.engine.events import ChatEvent
from core.stream_bridge.base import ChatEventCallback, StreamBridgeBase
from core.telemetry.logger import get_logger
from core.telemetry.session_logger import SessionFileLogger

_log = get_logger("stream_bridge.tiktok")


class TikTokChatBridge(StreamBridgeBase):
    """Listener TikTok Live: chat, gift, follow, share, dan like burst lewat TikTokLive."""

    platform_name = "tiktok"

    def __init__(
        self,
        on_event: ChatEventCallback,
        session_logger: SessionFileLogger | None = None,
    ) -> None:
        super().__init__(on_event)
        self._session_logger = session_logger
        self._like_accumulator: int = 0
        self._seq: int = 0
        self._client: TikTokLiveClient | None = None

    async def _run_session(self) -> None:
        unique_id = config.TIKTOK_UNIQUE_ID.strip().lstrip("@")
        if not unique_id:
            _log.info("TikTok bridge idle (VILULU_TIKTOK_UNIQUE_ID belum diisi)")
            while self._running:
                await asyncio.sleep(5.0)
            return

        client = TikTokLiveClient(unique_id=unique_id)
        client.on(CommentEvent)(self._on_comment)
        client.on(GiftEvent)(self._on_gift)
        client.on(LikeEvent)(self._on_like)
        client.on(FollowEvent)(self._on_follow)
        client.on(ShareEvent)(self._on_share)
        self._client = client
        _log.info("Menghubungkan ke TikTok Live @%s", unique_id)
        # Jika stream offline atau koneksi putus, exception naik ke supervisor
        # di StreamBridgeBase yang melakukan reconnect dengan backoff.
        await client.start()

    async def _on_comment(self, event: CommentEvent) -> None:
        await self._forward("chat", event.user, text=event.content or "")

    async def _on_gift(self, event: GiftEvent) -> None:
        gift = event.gift
        # Gift streakable dikirim berulang. Hanya teruskan saat streak selesai,
        # supaya satu rangkaian tidak memicu banyak ucapan terima kasih.
        if gift is not None and gift.streakable and not event.repeat_end:
            return
        await self._forward(
            "gift",
            event.user,
            gift_name=getattr(gift, "name", "") or "",
            gift_count=int(event.repeat_count or 1),
        )

    async def _on_like(self, event: LikeEvent) -> None:
        await self._forward("like", event.user, like_count=int(event.count or 1))

    async def _on_follow(self, event: FollowEvent) -> None:
        await self._forward("follow", event.user)

    async def _on_share(self, event: ShareEvent) -> None:
        await self._forward("share", event.user)

    async def _forward(
        self,
        event_type: str,
        user: Any,
        text: str = "",
        gift_name: str = "",
        gift_count: int = 1,
        like_count: int = 1,
    ) -> None:
        if user is None:
            return
        user_id = str(user.id)
        username = user.nickname or user.unique_id or user_id
        await self.handle_tiktok_event(
            event_type=event_type,
            user_id=user_id,
            username=username,
            text=text,
            gift_name=gift_name,
            gift_count=gift_count,
            like_count=like_count,
        )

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
        """Normalisasi, arsipkan, dan teruskan event chat/gift/follow/share/like-burst."""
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

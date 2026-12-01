"""YouTube Live Chat API asynchronous poller."""

from __future__ import annotations

import asyncio

import httpx

from core.scripts import config
from core.engine.events import ChatEvent
from core.stream_bridge.base import ChatEventCallback, StreamBridgeBase
from core.telemetry.logger import get_logger

_log = get_logger("stream_bridge.youtube")
_YT_VIDEOS_URL = "https://www.googleapis.com/youtube/v3/videos"
_YT_CHAT_URL = "https://www.googleapis.com/youtube/v3/liveChat/messages"


class YouTubeChatBridge(StreamBridgeBase):
    """Pure-text YouTube Data API v3 live chat poller."""

    platform_name = "youtube"

    def __init__(self, on_event: ChatEventCallback) -> None:
        super().__init__(on_event)
        self._seen_ids: set[str] = set()

    async def _fetch_live_chat_id(self, client: httpx.AsyncClient) -> str | None:
        resp = await client.get(
            _YT_VIDEOS_URL,
            params={
                "part": "liveStreamingDetails",
                "id": config.YOUTUBE_VIDEO_ID,
                "key": config.YOUTUBE_API_KEY,
            },
        )
        resp.raise_for_status()
        items = resp.json().get("items", [])
        if not items:
            return None
        return items[0].get("liveStreamingDetails", {}).get("activeLiveChatId")

    async def _run_session(self) -> None:
        if not config.YOUTUBE_VIDEO_ID or not config.YOUTUBE_API_KEY:
            _log.info("YouTube bridge idle (YOUTUBE_VIDEO_ID / YOUTUBE_API_KEY not configured)")
            while self._running:
                await asyncio.sleep(5.0)
            return

        async with httpx.AsyncClient(timeout=config.OLLAMA_READ_TIMEOUT_SECONDS) as client:
            live_chat_id = await self._fetch_live_chat_id(client)
            if not live_chat_id:
                raise RuntimeError("No activeLiveChatId found for configured YOUTUBE_VIDEO_ID")

            page_token: str | None = None
            _log.info("Connected YouTube Live Chat ID %s", live_chat_id)
            while self._running:
                params = {
                    "liveChatId": live_chat_id,
                    "part": "snippet,authorDetails",
                    "key": config.YOUTUBE_API_KEY,
                }
                if page_token:
                    params["pageToken"] = page_token
                resp = await client.get(_YT_CHAT_URL, params=params)
                resp.raise_for_status()
                data = resp.json()
                page_token = data.get("nextPageToken")
                for item in data.get("items", []):
                    msg_id = str(item.get("id", ""))
                    if msg_id in self._seen_ids:
                        continue
                    self._seen_ids.add(msg_id)
                    snippet = item.get("snippet", {})
                    author = item.get("authorDetails", {})
                    text = str(snippet.get("displayMessage", "")).strip()
                    if not text:
                        continue
                    await self._emit(
                        ChatEvent(
                            event_id=msg_id,
                            platform="youtube",
                            user_id=f"yt:{author.get('channelId', 'anon')}",
                            username=str(author.get("displayName", "PenontonYT")),
                            text=text,
                            event_type="chat",
                        )
                    )
                await asyncio.sleep(config.YOUTUBE_POLL_INTERVAL_SECONDS)

"""Twitch Live IRC over WebSocket chat connector."""

from __future__ import annotations

import re

import websockets

from core.scripts import config
from core.engine.events import ChatEvent
from core.stream_bridge.base import ChatEventCallback, StreamBridgeBase
from core.telemetry.logger import get_logger

_log = get_logger("stream_bridge.twitch")
_PRIVMSG_RE = re.compile(r"^:(?P<user>[^!]+)![^ ]+ PRIVMSG #[^ ]+ :(?P<msg>.+)$")


class TwitchChatBridge(StreamBridgeBase):
    """Pure-text WebSocket IRC listener for Twitch Live chat."""

    platform_name = "twitch"

    def __init__(self, on_event: ChatEventCallback) -> None:
        super().__init__(on_event)
        self._seq: int = 0

    async def _run_session(self) -> None:
        channel = config.TWITCH_CHANNEL.strip().lstrip("#").lower()
        if not channel:
            _log.info("Twitch bridge idle (TWITCH_CHANNEL not configured)")
            while self._running:
                await asyncio_sleep(5.0)
            return

        async with websockets.connect(config.TWITCH_IRC_WS_URL) as ws:
            token = config.TWITCH_OAUTH_TOKEN.strip()
            if token:
                auth_line = token if token.startswith("oauth:") else f"oauth:{token}"
                await ws.send(f"PASS {auth_line}")
            await ws.send(f"NICK {config.TWITCH_NICKNAME}")
            await ws.send(f"JOIN #{channel}")
            _log.info("Joined Twitch IRC channel #%s", channel)

            async for raw in ws:
                if not self._running:
                    break
                for line in str(raw).splitlines():
                    if line.startswith("PING"):
                        await ws.send("PONG :tmi.twitch.tv")
                        continue
                    match = _PRIVMSG_RE.match(line.strip())
                    if match:
                        self._seq += 1
                        username = match.group("user")
                        text = match.group("msg").strip()
                        await self._emit(
                            ChatEvent(
                                event_id=f"tw_{self._seq}",
                                platform="twitch",
                                user_id=f"tw:{username}",
                                username=username,
                                text=text,
                                event_type="chat",
                            )
                        )


async def asyncio_sleep(seconds: float) -> None:
    import asyncio
    await asyncio.sleep(seconds)

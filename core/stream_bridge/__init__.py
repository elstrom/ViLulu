"""Stream chat bridge package exports and factory."""

from __future__ import annotations

from core.stream_bridge.base import ChatEventCallback, StreamBridgeBase
from core.stream_bridge.mock_client import MockChatBridge
from core.stream_bridge.tiktok_client import TikTokChatBridge
from core.stream_bridge.twitch_client import TwitchChatBridge
from core.stream_bridge.youtube_client import YouTubeChatBridge


def create_stream_bridges(
    platforms: tuple[str, ...],
    on_event: ChatEventCallback,
) -> dict[str, StreamBridgeBase]:
    """Instantiate configured platform bridges cleanly."""
    registry: dict[str, type[StreamBridgeBase]] = {
        "mock": MockChatBridge,
        "tiktok": TikTokChatBridge,
        "youtube": YouTubeChatBridge,
        "twitch": TwitchChatBridge,
    }
    created: dict[str, StreamBridgeBase] = {}
    for platform in platforms:
        cls = registry.get(platform)
        if cls is None:
            raise ValueError(f"Unsupported stream platform '{platform}'")
        created[platform] = cls(on_event)
    return created


__all__ = [
    "ChatEventCallback",
    "MockChatBridge",
    "StreamBridgeBase",
    "TikTokChatBridge",
    "TwitchChatBridge",
    "YouTubeChatBridge",
    "create_stream_bridges",
]

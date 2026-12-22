"""Non-blocking Live2D avatar expression and gesture animation tool executors."""

from __future__ import annotations

from typing import Any, Protocol

from core.scripts import config
from core.engine.state_manager import StateManager
from core.telemetry.logger import get_logger

_log = get_logger("tools.avatar")


class AvatarControllerProtocol(Protocol):
    async def trigger_hotkey(self, hotkey_name: str) -> bool: ...


class AvatarToolbox:
    """Provides trigger_expression and play_animation tools routed to VTS or Godot."""

    def __init__(self, state: StateManager, avatar_client: AvatarControllerProtocol) -> None:
        self._state = state
        self._avatar_client = avatar_client

    async def trigger_expression(self, args: dict[str, Any]) -> dict[str, Any]:
        """Switch Live2D facial expression aligned with vocal tone."""
        emotion = str(args.get("emotion", "")).strip().lower()
        _log.info("[EXPR-TOOL] trigger_expression called: emotion=%r", emotion)
        hotkey = config.AVATAR_EXPRESSION_HOTKEYS.get(emotion)
        if hotkey is None:
            _log.error("[EXPR-TOOL] Unsupported emotion: %r (available: %s)", emotion, list(config.AVATAR_EXPRESSION_HOTKEYS.keys()))
            return {"ok": False, "error": f"Unsupported emotion '{emotion}'"}
        self._state.current_expression = emotion
        _log.info("[EXPR-TOOL] Sending hotkey to VTS: %r (emotion=%r)", hotkey, emotion)
        try:
            sent = await self._avatar_client.trigger_hotkey(hotkey)
            _log.info("[EXPR-TOOL] VTS hotkey sent: %s, emotion=%r", sent, emotion)
        except Exception as exc:
            _log.error("[EXPR-TOOL] VTS trigger_hotkey raised exception: %s", exc, exc_info=True)
            sent = False
        # Mirror the expression to the browser Live2D viewer (no-op without clients).
        try:
            from core.agent.live2d_bridge import broadcast_event

            await broadcast_event("expression", {"emotion": emotion})
            _log.debug("[EXPR-TOOL] Broadcasted to browser Live2D viewer: emotion=%r", emotion)
        except Exception as exc:
            _log.error("[EXPR-TOOL] Browser broadcast failed: %s", exc, exc_info=True)
        return {"ok": True, "emotion": emotion, "hotkey": hotkey, "sent": sent}

    async def play_animation(self, args: dict[str, Any]) -> dict[str, Any]:
        """Trigger Live2D gesture motion such as waving or pointing at banner."""
        motion_name = str(args.get("motion_name", "")).strip().lower()
        hotkey = config.AVATAR_MOTION_HOTKEYS.get(motion_name)
        if hotkey is None:
            _log.error("[EXPR-TOOL] Unsupported motion: %r (available: %s)", motion_name, list(config.AVATAR_MOTION_HOTKEYS.keys()))
            return {"ok": False, "error": f"Unsupported motion '{motion_name}'"}
        try:
            sent = await self._avatar_client.trigger_hotkey(hotkey)
            _log.info("[EXPR-TOOL] Motion hotkey sent: %s, motion=%r", sent, motion_name)
        except Exception as exc:
            _log.error("[EXPR-TOOL] VTS trigger_hotkey for motion raised exception: %s", exc, exc_info=True)
            sent = False
        return {"ok": True, "motion_name": motion_name, "hotkey": hotkey, "sent": sent}

"""Centralized runtime state for Operator Control Panel and OBS Overlay."""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any

from core.scripts import config
from core.telemetry.logger import utc_now_iso


@dataclass
class PinnedBannerState:
    """Currently displayed OBS Browser Source product banner."""

    product_id: str
    product: dict[str, Any]
    duration_seconds: int
    pinned_at_epoch: float
    expires_at_epoch: float

    def to_dict(self) -> dict[str, Any]:
        remaining = max(0, int(round(self.expires_at_epoch - time.time())))
        return {
            "active": remaining > 0,
            "product_id": self.product_id,
            "product": self.product,
            "duration_seconds": self.duration_seconds,
            "remaining_seconds": remaining,
            "expires_at_epoch": self.expires_at_epoch,
        }


@dataclass
class StateManager:
    """Holds live operational controls, active visuals, and subsystem health status."""

    is_running: bool = False
    is_muted: bool = False
    is_paused: bool = False
    is_speaking: bool = False
    is_generating_turn: bool = False
    current_scene: str = config.OBS_SCENE_NAMES[0]
    current_expression: str = "happy"
    pending_whispers: list[str] = field(default_factory=list)
    pinned_banner: PinnedBannerState | None = None
    last_chat_activity_monotonic: float = field(default_factory=time.monotonic)
    last_speech_finished_monotonic: float = 0.0
    has_viewer_activity: bool = False
    last_lulu_speech_text: str = ""
    component_health: dict[str, str] = field(
        default_factory=lambda: {
            "ollama": "initializing",
            "rag": "initializing",
            "audio": "initializing",
            "vts": "disconnected",
            "obs": "disconnected",
            "stream_bridge": "disconnected",
        }
    )
    updated_at: str = field(default_factory=utc_now_iso)

    def touch_chat_activity(self) -> None:
        self.last_chat_activity_monotonic = time.monotonic()
        self.updated_at = utc_now_iso()

    def mark_speech_finished(self) -> None:
        """Record the exact timestamp when TTS audio playback finishes."""
        now = time.monotonic()
        self.last_speech_finished_monotonic = now
        self.last_chat_activity_monotonic = now
        self.updated_at = utc_now_iso()

    def idle_reference_monotonic(self) -> float:
        """Return the timestamp from which quiet/idle duration should be measured."""
        return max(self.last_chat_activity_monotonic, self.last_speech_finished_monotonic)

    def audio_output_busy(self) -> bool:
        return self.is_speaking or self.is_generating_turn

    def set_health(self, component: str, status: str) -> None:
        self.component_health[component] = status
        self.updated_at = utc_now_iso()

    def add_whisper(self, instruction: str) -> None:
        clean = instruction.strip()
        if clean:
            self.pending_whispers.append(clean)
            self.updated_at = utc_now_iso()

    def pop_whisper(self) -> str:
        if not self.pending_whispers:
            return ""
        self.updated_at = utc_now_iso()
        return self.pending_whispers.pop(0)

    def set_pinned_banner(self, product: dict[str, Any], duration_seconds: int) -> PinnedBannerState:
        clamped = max(1, min(int(duration_seconds), config.OVERLAY_MAX_PIN_DURATION_SECONDS))
        now_epoch = time.time()
        self.pinned_banner = PinnedBannerState(
            product_id=str(product["id"]),
            product=product,
            duration_seconds=clamped,
            pinned_at_epoch=now_epoch,
            expires_at_epoch=now_epoch + clamped,
        )
        self.updated_at = utc_now_iso()
        return self.pinned_banner

    def clear_pinned_banner(self) -> None:
        self.pinned_banner = None
        self.updated_at = utc_now_iso()

    def get_active_banner_dict(self) -> dict[str, Any]:
        if self.pinned_banner is None:
            return {"active": False, "remaining_seconds": 0}
        data = self.pinned_banner.to_dict()
        if not data["active"]:
            self.pinned_banner = None
        return data

    def to_dashboard_dict(self) -> dict[str, Any]:
        return {
            "is_running": self.is_running,
            "is_muted": self.is_muted,
            "is_paused": self.is_paused,
            "is_speaking": self.is_speaking,
            "is_generating_turn": self.is_generating_turn,
            "current_scene": self.current_scene,
            "current_expression": self.current_expression,
            "pending_whispers": list(self.pending_whispers),
            "pinned_banner": self.get_active_banner_dict(),
            "last_lulu_speech_text": self.last_lulu_speech_text,
            "component_health": dict(self.component_health),
            "updated_at": self.updated_at,
        }

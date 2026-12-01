"""Non-blocking OBS Studio scene switching and Browser Source banner pinning tools."""

from __future__ import annotations

from typing import Any, Protocol

from core.scripts import config
from core.engine.state_manager import StateManager
from core.rag.retriever import HybridCatalogRetriever
from core.telemetry.logger import get_logger

_log = get_logger("tools.obs")


class OBSControllerProtocol(Protocol):
    async def set_scene(self, scene_name: str) -> bool: ...


class OverlayBroadcasterProtocol(Protocol):
    async def broadcast_banner(self, banner_state: dict[str, Any]) -> None: ...


class OBSToolbox:
    """Provides pin_product_banner and change_obs_scene non-blocking tools."""

    def __init__(
        self,
        retriever: HybridCatalogRetriever,
        state: StateManager,
        obs_client: OBSControllerProtocol,
        overlay_server: OverlayBroadcasterProtocol,
    ) -> None:
        self._retriever = retriever
        self._state = state
        self._obs_client = obs_client
        self._overlay_server = overlay_server

    async def pin_product_banner(self, args: dict[str, Any]) -> dict[str, Any]:
        """Pin product promo card on OBS Browser Source with countdown timer."""
        product_id = str(args.get("product_id", "")).strip().upper()
        raw_duration = args.get("duration_seconds")
        duration = int(raw_duration) if raw_duration is not None else config.OVERLAY_DEFAULT_PIN_DURATION_SECONDS

        product = self._retriever.get_by_id(product_id)
        if product is None:
            _log.warning("pin_product_banner requested unknown product_id=%s", product_id)
            return {"ok": False, "error": f"Unknown product_id: {product_id}"}

        pinned = self._state.set_pinned_banner(product, duration)
        banner_dict = pinned.to_dict()
        await self._overlay_server.broadcast_banner(banner_dict)
        _log.info("Pinned product banner %s for %ds", product_id, pinned.duration_seconds)
        return {"ok": True, "banner": banner_dict}

    async def change_obs_scene(self, args: dict[str, Any]) -> dict[str, Any]:
        """Switch OBS Studio active program scene."""
        scene_name = str(args.get("scene_name", "")).strip()
        if scene_name not in config.OBS_SCENE_NAMES:
            return {"ok": False, "error": f"Invalid scene '{scene_name}', allowed={config.OBS_SCENE_NAMES}"}
        self._state.current_scene = scene_name
        sent = await self._obs_client.set_scene(scene_name)
        return {"ok": True, "scene_name": scene_name, "obs_acknowledged": sent}

"""One-click pre-flight environment diagnostic for Project ViLulu."""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import websockets

from core.scripts import config
from core.audio import AudioPhraseCache, find_preferred_output_device
from core.llm import GeminiWebRelayClient, OllamaStreamingClient
from core.rag import HybridCatalogRetriever


async def check_tcp_ws(label: str, url: str, timeout: float) -> tuple[str, bool, str]:
    try:
        async with websockets.connect(url, open_timeout=timeout):
            return label, True, f"Connected ({url})"
    except Exception as exc:
        return label, False, f"Unavailable at {url} ({exc})"


async def main() -> int:
    print(f"=== {config.APP_TITLE} - Pre-Flight Environment Check ===
")
    all_core_ok = True

    print(f"[1] Python: {sys.version.split()[0]} (Target: 3.11+)")

    provider = config.LLM_PROVIDER
    if provider == "gemini_web":
        gemini_client = GeminiWebRelayClient()
        ok, latency_ms, status_labels = await gemini_client.check_health()
        await gemini_client.aclose()
        status_str = ", ".join(status_labels) if status_labels else "unreachable"
        print(f"[2] LLM Provider (gemini_web @ {config.WMB_RELAY_BASE_URL}): ok={ok} | ping={latency_ms} ms | status={status_str}")
        if not ok:
            all_core_ok = False
    else:
        ollama = OllamaStreamingClient()
        ok, latency_ms, models = await ollama.check_health()
        await ollama.aclose()
        has_model = config.OLLAMA_MODEL_NAME in models
        print(f"[2] Ollama Endpoint ({config.OLLAMA_BASE_URL}): ok={ok} | ping={latency_ms} ms | model '{config.OLLAMA_MODEL_NAME}' present={has_model}")
        if not ok or not has_model:
            all_core_ok = False

    retriever = HybridCatalogRetriever.from_disk()
    print(f"[3] Catalog RAM Mirror: {len(retriever.get_all_products())} products loaded from {config.CATALOG_FILE_PATH}")

    dev_idx, dev_name = find_preferred_output_device()
    vb_ok = any(kw.lower() in dev_name.lower() for kw in config.AUDIO_PREFERRED_DEVICE_KEYWORDS)
    print(f"[4] Audio Output Device: [{dev_idx}] {dev_name} | VB-Audio Cable Detected={vb_ok}")

    vts_label, vts_ok, vts_msg = await check_tcp_ws("VTube Studio WS", config.VTS_WS_URL, config.VTS_CONNECT_TIMEOUT_SECONDS)
    obs_label, obs_ok, obs_msg = await check_tcp_ws("OBS Studio WS v5", config.OBS_WS_URL, config.OBS_CONNECT_TIMEOUT_SECONDS)
    print(f"[5] {vts_label}: ok={vts_ok} | {vts_msg}")
    print(f"[6] {obs_label}: ok={obs_ok} | {obs_msg}")

    cached_count = len(list(config.AUDIO_CACHE_DIR.glob("*.pcm"))) if config.AUDIO_CACHE_DIR.exists() else 0
    expected_phrase_count = len(AudioPhraseCache()._expected_phrases())
    print(f"[7] Pre-Rendered Audio Cache: {cached_count}/{expected_phrase_count} phrases ready in {config.AUDIO_CACHE_DIR}")
    live2d_files = list(config.LIVE2D_ASSETS_DIR.glob("*.moc3")) if config.LIVE2D_ASSETS_DIR.exists() else []
    print(f"[8] Live2D Rig (.moc3): {len(live2d_files)} model file(s) in {config.LIVE2D_ASSETS_DIR}")

    print("
Summary:", "CORE READY FOR PIPELINE" if all_core_ok else "CORE CHECK FAILED (see above)")
    return 0 if all_core_ok else 1


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))

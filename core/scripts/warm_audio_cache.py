"""Pre-render all greeting, bridge, and CTA audio phrases for 0 ms live playback."""

from __future__ import annotations

import asyncio
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.scripts import config
from core.audio import AudioPhraseCache, create_tts_engine


async def main() -> int:
    t0 = time.perf_counter()
    engine = create_tts_engine(config.TTS_ACTIVE_ENGINE)
    cache = AudioPhraseCache()
    try:
        sizes = await cache.warm_all(engine)
    finally:
        await engine.aclose()

    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    print(f"Warmed {len(sizes)} phrases using {engine.name} in {elapsed_ms:.1f} ms:")
    for key, byte_len in sizes.items():
        duration_s = byte_len / (config.AUDIO_SAMPLE_RATE * config.AUDIO_CHANNELS * 2)
        print(f"  - {key}: {byte_len} PCM bytes ({duration_s:.2f}s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))

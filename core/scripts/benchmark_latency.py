"""End-to-end latency & burst benchmark measuring TTFT, TTFA, P50, P95, and P99."""

from __future__ import annotations

import argparse
import asyncio
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.scripts import config
from core.engine.events import ChatEvent
from core.engine.orchestrator import ViLuluOrchestrator


async def run_benchmark(turns: int, live: bool) -> int:
    orchestrator = ViLuluOrchestrator(
        persist_logs=False,
        enable_bridges=False,
        enable_external_ws=False,
    )
    # Disable real speaker output during benchmark so measurements reflect pipeline latency only
    original_playback = config.AUDIO_PLAYBACK_ENABLED
    config.AUDIO_PLAYBACK_ENABLED = False
    await orchestrator.start(start_workers=False, wait_warmup=live)
    try:

        prompts = [
            ("Kak Budi", "Etalase 1 serum vitamin c harganya berapa kak, stok masih ready?", "chat"),
            ("Sinta_99", "Sunscreen etalase 2 cocok buat kulit berminyak gak?", "chat"),
            ("RaniPutri", "Bisa bayar di tempat COD gak kak?", "chat"),
            ("RikoPratama", "Earbuds TWS etalase 9 tahan berapa jam baterainya dan berapa harganya?", "chat"),
            ("DewiLestari", "Cardigan rajut etalase 5 ada warna krem gak kak?", "chat"),
        ]

        print(f"Running {turns} benchmark turns (live={live})...")
        for i in range(turns):
            user, text, etype = prompts[i % len(prompts)]
            evt = ChatEvent(
                event_id=f"bench_{i}",
                platform="mock",
                user_id=f"bench_u_{i}",
                username=user,
                text=text,
                event_type=etype,
            )
            res = await orchestrator.ingest_event(evt)
            task, _ = orchestrator.queue.pop_ready()
            if task is not None:
                t0 = time.perf_counter()
                out = await orchestrator.process_task(task)
                wall = (time.perf_counter() - t0) * 1000.0
                tel = out["telemetry"]
                print(
                    f"  Turn {i+1}: TTFT={tel['ttft_ms']}ms | TTFA={tel['ttfa_ms']}ms | "
                    f"Total={wall:.1f}ms | Alert={tel['alert_level']} | Reply='{out['reply'][:70]}...'"
                )
            else:
                print(f"  Turn {i+1} skipped ({res})")

        summary = orchestrator.latency_tracker.summary()
        print("\n=== Benchmark Summary ===")
        print(
            f"Samples={summary['sample_count']} | Avg TTFA={summary['ttfa_avg_ms']}ms | "
            f"P50={summary['ttfa_p50_ms']}ms | P95={summary['ttfa_p95_ms']}ms | P99={summary['ttfa_p99_ms']}ms"
        )
        print(f"Avg TTFT={summary['ttft_avg_ms']}ms | KPI Target < {config.KPI_MAX_TTFA_MS}ms")
        return 0
    finally:
        await orchestrator.stop()
        config.AUDIO_PLAYBACK_ENABLED = original_playback


def main() -> int:
    parser = argparse.ArgumentParser(description="Benchmark ViLulu end-to-end TTFT and TTFA latency.")
    parser.add_argument("--turns", type=int, default=4, help="Number of turns to run")
    parser.add_argument("--live", action="store_true", default=True, help="Benchmark live Ollama + Edge-TTS")
    args = parser.parse_args()
    return asyncio.run(run_benchmark(args.turns, args.live))


if __name__ == "__main__":
    raise SystemExit(main())

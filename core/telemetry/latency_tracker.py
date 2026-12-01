"""Per-stage millisecond latency tracker for TTFT and TTFA KPI monitoring."""

from __future__ import annotations

import time
from collections import deque
from dataclasses import dataclass, field
from typing import Any

from core.scripts import config
from core.telemetry.logger import append_jsonl, get_logger

_log = get_logger("telemetry.latency")


def _percentile(sorted_values: list[float], pct: float) -> float:
    """Compute linear-interpolated percentile on an already-sorted list."""
    if not sorted_values:
        return 0.0
    if len(sorted_values) == 1:
        return round(sorted_values[0], 2)
    rank = (len(sorted_values) - 1) * (pct / 100.0)
    low = int(rank)
    high = min(low + 1, len(sorted_values) - 1)
    frac = rank - low
    val = sorted_values[low] * (1.0 - frac) + sorted_values[high] * frac
    return round(val, 2)


@dataclass
class LatencySpan:
    """Mutable timer capturing stage checkpoints for one user turn."""

    turn_id: str
    priority: int
    source: str
    t_start: float = field(default_factory=time.perf_counter)
    marks: dict[str, float] = field(default_factory=dict)
    durations_ms: dict[str, float] = field(default_factory=dict)
    ttfa_ms: float | None = None
    ttft_ms: float | None = None
    total_turn_ms: float | None = None

    def mark(self, stage: str) -> float:
        """Record elapsed milliseconds since t_start for a pipeline checkpoint."""
        elapsed = round((time.perf_counter() - self.t_start) * 1000.0, 2)
        self.marks[stage] = elapsed
        return elapsed

    def record_duration(self, metric_name: str, duration_ms: float) -> None:
        """Store an explicit stage duration in milliseconds."""
        self.durations_ms[metric_name] = round(duration_ms, 2)

    def mark_ttft(self) -> float:
        """Mark Time-to-First-Token (TTFT) from turn start."""
        self.ttft_ms = self.mark("ttft")
        return self.ttft_ms

    def mark_ttfa(self) -> float:
        """Mark Time-to-First-Audio (TTFA) from turn start."""
        self.ttfa_ms = self.mark("ttfa")
        return self.ttfa_ms

    def finalize(self) -> float:
        """Mark total turn completion duration."""
        self.total_turn_ms = self.mark("total_turn")
        return self.total_turn_ms

    def to_dict(self) -> dict[str, Any]:
        """Serialize latency measurements for dashboard & JSONL persistence."""
        return {
            "turn_id": self.turn_id,
            "priority": self.priority,
            "source": self.source,
            "ttft_ms": self.ttft_ms,
            "ttfa_ms": self.ttfa_ms,
            "total_turn_ms": self.total_turn_ms,
            "durations_ms": dict(self.durations_ms),
            "marks": dict(self.marks),
        }


class LatencyTracker:
    """Aggregates per-turn TTFT/TTFA distributions and evaluates KPI alerts."""

    def __init__(self, persist_logs: bool) -> None:
        self._persist_logs = persist_logs
        self._history: deque[dict[str, Any]] = deque(maxlen=config.TELEMETRY_HISTORY_WINDOW_SIZE)

    def start_span(self, turn_id: str, priority: int, source: str) -> LatencySpan:
        """Create and return a fresh LatencySpan starting right now."""
        return LatencySpan(turn_id=turn_id, priority=priority, source=source)

    def commit_span(self, span: LatencySpan) -> dict[str, Any]:
        """Record a completed span into rolling statistics and optional JSONL log."""
        if span.total_turn_ms is None:
            span.finalize()
        record = span.to_dict()
        ttfa = record.get("ttfa_ms")
        record["alert_level"] = self.classify_alert(ttfa)
        self._history.append(record)
        if self._persist_logs:
            try:
                append_jsonl(config.TELEMETRY_LOG_FILE_PATH, record)
            except OSError as exc:
                _log.warning("Failed writing telemetry JSONL: %s", exc)
        return record

    @staticmethod
    def classify_alert(ttfa_ms: float | None) -> str:
        """Classify TTFA against configured yellow/red KPI alert thresholds."""
        if ttfa_ms is None:
            return "unknown"
        if ttfa_ms >= config.ALERT_TTFA_RED_MS:
            return "red"
        if ttfa_ms >= config.ALERT_TTFA_YELLOW_MS:
            return "yellow"
        return "green"

    def summary(self) -> dict[str, Any]:
        """Return rolling P50/P95/P99 and average TTFT/TTFA statistics."""
        ttfa_vals = sorted(r["ttfa_ms"] for r in self._history if r.get("ttfa_ms") is not None)
        ttft_vals = sorted(r["ttft_ms"] for r in self._history if r.get("ttft_ms") is not None)
        latest = self._history[-1] if self._history else None
        avg_ttfa = round(sum(ttfa_vals) / len(ttfa_vals), 2) if ttfa_vals else 0.0
        avg_ttft = round(sum(ttft_vals) / len(ttft_vals), 2) if ttft_vals else 0.0
        return {
            "sample_count": len(self._history),
            "ttfa_avg_ms": avg_ttfa,
            "ttfa_p50_ms": _percentile(ttfa_vals, 50.0),
            "ttfa_p95_ms": _percentile(ttfa_vals, 95.0),
            "ttfa_p99_ms": _percentile(ttfa_vals, 99.0),
            "ttft_avg_ms": avg_ttft,
            "ttft_p50_ms": _percentile(ttft_vals, 50.0),
            "ttft_p95_ms": _percentile(ttft_vals, 95.0),
            "kpi_target_ms": config.KPI_MAX_TTFA_MS,
            "kpi_optimal_ms": config.KPI_TARGET_TTFA_OPTIMAL_MS,
            "latest_alert": latest.get("alert_level") if latest else "green",
            "latest": latest,
            "recent": list(self._history)[-20:],
        }

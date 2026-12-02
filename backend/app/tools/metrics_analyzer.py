from __future__ import annotations

import csv
import statistics

from pydantic import BaseModel, Field

from ..schemas import StrictOut
from .base import Tool, ToolError
from .logparse import iso, parse_ts
from .security import safe_resolve

DEFAULT_THRESHOLDS = {"cpu_percent": 85.0, "memory_percent": 90.0, "latency_p95_ms": 1000.0}


class MetricsInput(BaseModel):
    path: str = Field(description="CSV with a timestamp column, e.g. metrics/app.csv")
    thresholds: dict[str, float] | None = None


class MetricSummary(StrictOut):
    name: str
    mean: float
    median: float
    max: float
    p95: float
    baseline_median: float
    anomaly_count: int
    anomaly_onset: str | None = None
    threshold: float | None = None
    violations: int = 0
    first_violation: str | None = None
    peak_ts: str | None = None
    trend: str = "flat"
    anomalous: bool = False


class MetricsOutput(StrictOut):
    rows: int = 0
    first_ts: str | None = None
    last_ts: str | None = None
    metrics: list[MetricSummary] = []
    anomalous_metrics: list[str] = []
    normal_metrics: list[str] = []
    warnings: list[str] = []


def _mad(v):
    m = statistics.median(v)
    return statistics.median([abs(x - m) for x in v]) * 1.4826


class MetricsAnalyzer(Tool):
    name = "metrics_analyzer"
    description = ("Analyze CPU, memory, latency and other operational metrics from a CSV with deterministic statistics: "
                   "robust baseline (median/MAD of the first third), sustained anomalies, threshold violations and trends.")
    input_model, output_model = MetricsInput, MetricsOutput

    def run(self, a: MetricsInput, ctx):
        p = safe_resolve(ctx.settings.data_root, a.path, "metrics", 2_000_000)
        rows = list(csv.DictReader(p.read_text().splitlines()))
        if not rows or "timestamp" not in rows[0]:
            raise ToolError("parse_error", "metrics CSV must have a 'timestamp' column and at least one row")
        ts = [parse_ts(r["timestamp"]) for r in rows]
        if any(t is None for t in ts):
            raise ToolError("parse_error", "unparseable timestamp in metrics CSV")
        thr = {**DEFAULT_THRESHOLDS, **(a.thresholds or {})}
        out, warns = [], []
        for col in [c for c in rows[0] if c != "timestamp"]:
            try:
                v = [float(r[col]) for r in rows]
            except (ValueError, TypeError):
                warns.append(f"column '{col}' skipped: non-numeric values")
                continue
            n = len(v)
            third = v[: max(3, n // 3)]
            base = statistics.median(third)
            spread = max(_mad(third), 0.1 * abs(base), 1e-6)
            flags = [x > base + 6 * spread for x in v]
            onset = next((ts[i] for i in range(n - 2) if flags[i] and flags[i + 1] and flags[i + 2]), None)
            limit = thr.get(col)
            viol = [i for i, x in enumerate(v) if limit is not None and x > limit]
            q = max(1, n // 4)
            first_q, last_q = statistics.mean(v[:q]), statistics.mean(v[-q:])
            trend = "rising" if last_q > first_q * 1.25 else "falling" if last_q < first_q * 0.75 else "flat"
            peak = max(range(n), key=lambda i: v[i])
            s = sorted(v)
            out.append(MetricSummary(
                name=col, mean=round(statistics.mean(v), 2), median=round(statistics.median(v), 2), max=round(max(v), 2),
                p95=round(s[min(n - 1, int(0.95 * n))], 2), baseline_median=round(base, 2), anomaly_count=sum(flags),
                anomaly_onset=iso(onset), threshold=limit, violations=len(viol),
                first_violation=iso(ts[viol[0]]) if viol else None, peak_ts=iso(ts[peak]), trend=trend,
                anomalous=bool(onset or viol)))
        return MetricsOutput(rows=len(rows), first_ts=iso(ts[0]), last_ts=iso(ts[-1]), metrics=out,
                             anomalous_metrics=[m.name for m in out if m.anomalous],
                             normal_metrics=[m.name for m in out if not m.anomalous], warnings=warns)

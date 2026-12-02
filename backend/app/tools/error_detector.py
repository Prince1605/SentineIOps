from __future__ import annotations

import statistics
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from typing import Literal

from pydantic import BaseModel, Field

from ..schemas import StrictOut
from .base import Tool, ToolError
from .logparse import in_range, iso, parse_log_text, signature
from .security import safe_resolve, sanitize_text
from .signals import classify


class ErrorDetectorInput(BaseModel):
    path: str
    parser: Literal["auto", "json", "text", "generic"] = "auto"
    window_minutes: int = Field(5, ge=1, le=60)
    pivot: datetime | None = Field(None, description="Optional timestamp (e.g. a deployment) to compare error counts before/after")
    pivot_window_minutes: int = Field(30, ge=5, le=240)
    start: datetime | None = None
    end: datetime | None = None


class Bucket(StrictOut):
    start: str
    errors: int


class Spike(StrictOut):
    start: str
    errors: int
    ratio: float
    top_signatures: list[str] = []


class Group(StrictOut):
    signature: str
    count: int
    category: str


class Pivot(StrictOut):
    pivot: str
    window_minutes: int
    before_errors: int
    after_errors: int


class ErrorDetectorOutput(StrictOut):
    parser_used: str = ""
    total_errors: int = 0
    bucket_minutes: int = 5
    buckets: list[Bucket] = []
    baseline_per_bucket: float = 0.0
    spikes: list[Spike] = []
    spike_onset: str | None = None
    peak_errors: int = 0
    groups: list[Group] = []
    pivot: Pivot | None = None


class ErrorPatternDetector(Tool):
    name = "error_pattern_detector"
    description = ("Bucket ERROR/FATAL entries over time, detect error spikes against the median baseline, group "
                   "recurring exceptions and optionally compare error counts before/after a pivot timestamp such as a deployment.")
    input_model, output_model = ErrorDetectorInput, ErrorDetectorOutput

    def run(self, a: ErrorDetectorInput, ctx):
        p = safe_resolve(ctx.settings.data_root, a.path, "logs", 5_000_000)
        pr = parse_log_text(p.read_text(errors="replace"), a.parser)
        if pr.total and pr.ratio < 0.5:
            raise ToolError("parse_error", f"parser '{pr.parser}' parsed only {pr.parsed}/{pr.total} lines", False,
                            "generic" if a.parser != "generic" else None)
        entries = [e for e in pr.entries if in_range(e, a.start, a.end)]
        if not entries:
            return ErrorDetectorOutput(parser_used=pr.parser)
        errs = [e for e in entries if e.level in ("ERROR", "FATAL")]
        w = a.window_minutes * 60
        t0 = int(entries[0].ts.timestamp() // w * w)
        t1 = int(entries[-1].ts.timestamp() // w * w)
        n = (t1 - t0) // w + 1
        counts = [0] * n
        sigs: dict[int, Counter] = defaultdict(Counter)
        for e in errs:
            i = (int(e.ts.timestamp()) - t0) // w
            counts[i] += 1
            sigs[i][signature(e.message)] += 1
        base = float(statistics.median(counts))
        thr = max(3.0, 3 * max(base, 1.0))
        spikes = [Spike(start=iso(datetime.fromtimestamp(t0 + i * w, tz=timezone.utc)), errors=c,
                        ratio=round(c / max(base, 1.0), 1), top_signatures=[s for s, _ in sigs[i].most_common(2)])
                  for i, c in enumerate(counts) if c >= thr]
        gc = Counter(signature(e.message) for e in errs)
        cat = {signature(e.message): classify(e.message) for e in errs}
        pivot = None
        if a.pivot:
            pv = a.pivot if a.pivot.tzinfo else a.pivot.replace(tzinfo=timezone.utc)
            d = timedelta(minutes=a.pivot_window_minutes)
            pivot = Pivot(pivot=iso(pv), window_minutes=a.pivot_window_minutes,
                          before_errors=sum(1 for e in errs if pv - d <= e.ts < pv),
                          after_errors=sum(1 for e in errs if pv <= e.ts < pv + d))
        return ErrorDetectorOutput(
            parser_used=pr.parser, total_errors=len(errs), bucket_minutes=a.window_minutes,
            buckets=[Bucket(start=iso(datetime.fromtimestamp(t0 + i * w, tz=timezone.utc)), errors=c) for i, c in enumerate(counts)][:300],
            baseline_per_bucket=base, spikes=spikes, spike_onset=spikes[0].start if spikes else None,
            peak_errors=max(counts), groups=[Group(signature=sanitize_text(s, 110)[0], count=c, category=cat[s]) for s, c in gc.most_common(5)],
            pivot=pivot)

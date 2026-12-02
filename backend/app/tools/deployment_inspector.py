from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

from pydantic import BaseModel, Field

from ..schemas import StrictOut
from .base import Tool, ToolError
from .logparse import iso, parse_ts
from .security import safe_resolve, sanitize_text


class DeploymentInput(BaseModel):
    path: str = Field(description="Deployment records JSON, e.g. deployments/app.json")
    incident_time: datetime | None = None
    lookback_hours: int = Field(24, ge=1, le=168)
    window_minutes: int = Field(60, ge=5, le=720)


class DeployRecord(StrictOut):
    id: str
    timestamp: str
    version: str | None = None
    commit: str | None = None
    author: str | None = None
    message: str | None = None
    status: str | None = None
    changed_files: list[str] = []
    minutes_before_incident: float | None = None


class DeploymentOutput(StrictOut):
    total_records: int = 0
    incident_time_used: str | None = None
    recent: list[DeployRecord] = []
    nearest_before_incident: DeployRecord | None = None
    within_window: bool = False
    window_minutes: int = 60
    warnings: list[str] = []


class DeploymentInspector(Tool):
    name = "deployment_inspector"
    description = ("Read deployment records (synthetic JSON), list deployments in the lookback period and compare "
                   "the nearest deployment's timestamp with the incident timestamp.")
    input_model, output_model = DeploymentInput, DeploymentOutput

    def run(self, a: DeploymentInput, ctx):
        p = safe_resolve(ctx.settings.data_root, a.path, "deployments", 1_000_000)
        try:
            raw = json.loads(p.read_text())
        except ValueError as e:
            raise ToolError("parse_error", f"invalid deployment JSON: {e}")
        if not isinstance(raw, list):
            raise ToolError("parse_error", "deployment file must contain a JSON list")
        warns, recs = [], []
        for r in raw:
            ts = parse_ts(r.get("timestamp")) if isinstance(r, dict) else None
            if ts is None:
                warns.append("record skipped: unparseable timestamp")
                continue
            recs.append((ts, r))
        recs.sort(key=lambda x: x[0])
        ref = a.incident_time
        if ref is not None and ref.tzinfo is None:
            ref = ref.replace(tzinfo=timezone.utc)
        if ref is None and recs:
            ref = recs[-1][0]
            warns.append("no incident_time supplied; used latest deployment as reference")
        before = [(t, r) for t, r in recs if ref and t <= ref]
        if ref and len(before) < len(recs):
            warns.append(f"{len(recs) - len(before)} deployment(s) occur after the incident time and were ignored")

        def rec(t, r):
            msg, _ = sanitize_text(str(r.get("message", "")), 160)
            return DeployRecord(id=str(r.get("id", "?")), timestamp=iso(t), version=r.get("version"), commit=r.get("commit"),
                                author=r.get("author"), message=msg, status=r.get("status"),
                                changed_files=[str(x) for x in r.get("changed_files", [])][:10],
                                minutes_before_incident=round((ref - t).total_seconds() / 60, 1) if ref else None)

        recent = [rec(t, r) for t, r in before if ref - t <= timedelta(hours=a.lookback_hours)]
        nearest = rec(*before[-1]) if before else None
        within = bool(nearest and nearest.minutes_before_incident is not None
                      and nearest.minutes_before_incident <= a.window_minutes)
        return DeploymentOutput(total_records=len(recs), incident_time_used=iso(ref), recent=recent[-10:],
                                nearest_before_incident=nearest, within_window=within,
                                window_minutes=a.window_minutes, warnings=warns)

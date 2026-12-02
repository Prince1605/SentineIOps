from __future__ import annotations

import json
import sqlite3
import time

from pydantic import BaseModel, Field

from ..schemas import StrictOut
from .base import Tool, ToolError


class DatabaseInput(BaseModel):
    target: str = Field(pattern=r"^[A-Za-z0-9_.\-]{1,64}$", description="Name of a configured test database in databases/")
    repeats: int = Field(3, ge=1, le=5)


class PoolStats(StrictOut):
    max: int
    in_use: int
    waiting: int


class DatabaseOutput(StrictOut):
    target: str = ""
    reachable: bool = False
    latency_ms_avg: float | None = None
    latency_ms_max: float | None = None
    integrity: str | None = None
    table_count: int | None = None
    pool: PoolStats | None = None
    pool_exhausted: bool = False
    error: str | None = None


class DatabaseHealthChecker(Tool):
    name = "database_health_checker"
    description = ("Read-only health check of a configured test database: connectivity, query latency, integrity "
                   "check and (if available) connection-pool statistics. Never runs caller-supplied SQL.")
    input_model, output_model = DatabaseInput, DatabaseOutput

    def run(self, a: DatabaseInput, ctx):
        root = (ctx.settings.data_root / "databases").resolve()
        path = (root / a.target).resolve()
        if root not in path.parents:
            raise ToolError("policy_violation", "target outside databases/")
        pool = None
        pf = root / f"{a.target}.pool.json"
        if pf.is_file():
            try:
                pool = PoolStats.model_validate(json.loads(pf.read_text()))
            except Exception:
                pool = None
        exhausted = bool(pool and pool.in_use >= pool.max and pool.waiting > 0)
        if not path.is_file():
            return DatabaseOutput(target=a.target, reachable=False, pool=pool, pool_exhausted=exhausted,
                                  error="unable to open database file (not found / not reachable)")
        try:
            con = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=2)
            lat = []
            for _ in range(a.repeats):  # fixed, read-only statements only
                t = time.perf_counter()
                con.execute("SELECT count(*) FROM sqlite_master").fetchone()
                lat.append((time.perf_counter() - t) * 1000)
            integ = con.execute("PRAGMA quick_check").fetchone()[0]
            tables = con.execute("SELECT count(*) FROM sqlite_master WHERE type='table'").fetchone()[0]
            con.close()
        except sqlite3.Error as e:
            return DatabaseOutput(target=a.target, reachable=False, pool=pool, pool_exhausted=exhausted, error=str(e)[:200])
        return DatabaseOutput(target=a.target, reachable=True, latency_ms_avg=round(sum(lat) / len(lat), 3),
                              latency_ms_max=round(max(lat), 3), integrity=integ, table_count=tables, pool=pool,
                              pool_exhausted=exhausted)

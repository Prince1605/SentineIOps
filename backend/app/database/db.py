"""SQLite persistence using the standard library (no ORM needed for two tables)."""
from __future__ import annotations

import json
import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS investigations (
  id TEXT PRIMARY KEY, goal TEXT NOT NULL, service TEXT, scenario TEXT, status TEXT NOT NULL,
  request TEXT NOT NULL, report TEXT, stats TEXT, root_cause TEXT, severity TEXT, error TEXT,
  created_at TEXT NOT NULL, finished_at TEXT);
CREATE TABLE IF NOT EXISTS events (
  id INTEGER PRIMARY KEY AUTOINCREMENT, investigation_id TEXT NOT NULL, ts TEXT NOT NULL, type TEXT NOT NULL, data TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS idx_events_inv ON events(investigation_id, id);
"""


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


class Database:
    def __init__(self, path: Path | str):
        self.path = str(path)
        self._lock = threading.Lock()
        with self._conn() as c:
            c.executescript(SCHEMA)

    def _conn(self):
        c = sqlite3.connect(self.path, timeout=10, check_same_thread=False)
        c.row_factory = sqlite3.Row
        return c

    def _exec(self, sql, args=()):
        with self._lock:
            c = self._conn()
            try:
                cur = c.execute(sql, args)
                c.commit()
                return cur.lastrowid
            finally:
                c.close()

    def _q(self, sql, args=()):
        c = self._conn()
        try:
            return [dict(r) for r in c.execute(sql, args).fetchall()]
        finally:
            c.close()

    def create(self, inv_id, req) -> None:
        self._exec("INSERT INTO investigations(id,goal,service,scenario,status,request,created_at) VALUES (?,?,?,?,?,?,?)",
                   (inv_id, req.goal, req.service, req.scenario, "queued", req.model_dump_json(), now()))

    def update(self, inv_id, **f) -> None:
        cols = ", ".join(f"{k}=?" for k in f)
        self._exec(f"UPDATE investigations SET {cols} WHERE id=?", (*f.values(), inv_id))

    def add_event(self, inv_id, type, data) -> int:
        return self._exec("INSERT INTO events(investigation_id,ts,type,data) VALUES (?,?,?,?)", (inv_id, now(), type, json.dumps(data, default=str)))

    def events(self, inv_id, after=0):
        rows = self._q("SELECT id,ts,type,data FROM events WHERE investigation_id=? AND id>? ORDER BY id", (inv_id, after))
        return [{"id": r["id"], "ts": r["ts"], "type": r["type"], "data": json.loads(r["data"])} for r in rows]

    def get(self, inv_id):
        r = self._q("SELECT * FROM investigations WHERE id=?", (inv_id,))
        return r[0] if r else None

    def list(self, limit=50):
        return self._q("SELECT id,goal,service,scenario,status,root_cause,severity,stats,created_at,finished_at FROM investigations ORDER BY created_at DESC LIMIT ?", (limit,))

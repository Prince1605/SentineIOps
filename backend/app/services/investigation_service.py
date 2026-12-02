"""Orchestrates one investigation: context -> LLM/registry/controller -> persistence + events."""
from __future__ import annotations

import json
import threading
import uuid

from ..agent.controller import Controller
from ..agent.mock_llm import MockLLM
from ..agent.openai_llm import OpenAILLM
from ..config import Settings
from ..database.db import Database, now
from ..schemas import InvestigationRequest
from ..testing.failure_injection import FailureInjector
from ..tools.registry import build_registry


class ScenarioNotFound(Exception):
    pass


def list_scenarios(settings: Settings) -> list[dict]:
    out = []
    for p in sorted((settings.data_root / "incidents").glob("*.json")):
        d = json.loads(p.read_text())
        out.append({k: d[k] for k in ("id", "title", "description", "service", "goal", "incident_time")} | {"sources": list(d["data_sources"])})
    return out


def load_context(settings: Settings, req: InvestigationRequest) -> dict:
    ctx = {"scenario": None, "service": req.service, "incident_time": None, "title": None, "sources": {}}
    if not req.scenario:
        return ctx
    p = settings.data_root / "incidents" / f"{req.scenario}.json"
    if not p.is_file():
        raise ScenarioNotFound(req.scenario)
    d = json.loads(p.read_text())  # note: ground_truth.json is never read here
    src = dict(d["data_sources"])
    src["api"] = settings.demo_base_url.rstrip("/") + src["api"]
    wanted = req.data_sources if req.data_sources is not None else list(src)
    ctx.update(scenario=d["id"], service=req.service or d["service"], incident_time=d["incident_time"], title=d["title"],
               sources={k: v for k, v in src.items() if k in wanted})
    return ctx


class InvestigationService:
    def __init__(self, settings: Settings, db: Database):
        self.settings, self.db = settings, db

    def validate(self, req: InvestigationRequest) -> None:
        mode = req.llm_mode or self.settings.llm_mode
        if mode == "openai" and not self.settings.openai_api_key:
            raise ValueError("OPENAI_API_KEY is not set; use llm_mode='mock' or configure the key")
        if req.failure_injection and not self.settings.allow_failure_injection:
            raise ValueError("failure injection is disabled on this server")
        if req.scenario:
            load_context(self.settings, req)

    def create(self, req: InvestigationRequest) -> str:
        inv_id = "INV-" + uuid.uuid4().hex[:8].upper()
        self.db.create(inv_id, req)
        return inv_id

    def start_background(self, inv_id: str) -> None:
        threading.Thread(target=self.run, args=(inv_id,), daemon=True, name=inv_id).start()

    def run(self, inv_id: str, llm=None, registry=None, sleep=None) -> dict:
        row = self.db.get(inv_id)
        req = InvestigationRequest.model_validate_json(row["request"])
        self.db.update(inv_id, status="running")
        emit = lambda t, d: self.db.add_event(inv_id, t, d)  # noqa: E731
        try:
            ctx = load_context(self.settings, req)
            mode = req.llm_mode or self.settings.llm_mode
            injector = FailureInjector(req.failure_injection) if req.failure_injection else None
            registry = registry or build_registry(self.settings, injector)
            llm = llm or (OpenAILLM(self.settings) if mode == "openai" else MockLLM())
            kw = {"sleep": sleep} if sleep else {}
            res = Controller(self.settings, registry, llm, emit, req, ctx, inv_id, mode, **kw).run()
            if res["status"] == "needs_input":
                self.db.update(inv_id, status="needs_input", finished_at=now(), error=json.dumps(res["questions"]))
            else:
                r = res["report"]
                self.db.update(inv_id, status="completed", finished_at=now(), report=json.dumps(r), stats=json.dumps(r["stats"]),
                               root_cause=json.dumps(r["root_cause"]), severity=r["severity"]["level"])
            return res
        except Exception as e:  # last-resort guard: record and surface, never hang in 'running'
            emit("error", {"message": f"{type(e).__name__}: {e}"})
            self.db.update(inv_id, status="failed", finished_at=now(), error=str(e)[:500])
            return {"status": "failed", "error": str(e), "report": None}

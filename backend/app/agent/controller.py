"""Agent controller: plan -> act -> observe -> reflect/recover, with hard limits enforced OUTSIDE the LLM."""
from __future__ import annotations

import json
import time
from typing import Callable

from ..config import Settings
from ..schemas import GoalSpec, InvestigationRequest, Reflection, Task
from ..tools.registry import ToolRegistry
from . import analysis
from .evidence import extract_evidence
from .mock_llm import MockLLM
from .recovery import RecoveryPolicy, RecoveryState, is_empty
from .report import build_report
from .state import AgentState

SOURCE_TOOLS = {"logs": {"log_analyzer", "error_pattern_detector"}, "deployments": {"deployment_inspector"},
                "metrics": {"metrics_analyzer"}, "api": {"api_health_checker"}, "database": {"database_health_checker"}}


def fingerprint(tool: str, inputs: dict) -> str:
    return tool + ":" + json.dumps(inputs, sort_keys=True, default=str)


class Controller:
    def __init__(self, settings: Settings, registry: ToolRegistry, llm, emit: Callable[[str, dict], None], request: InvestigationRequest,
                 context: dict, investigation_id: str, llm_mode: str = "mock", sleep: Callable[[float], None] = time.sleep):
        self.s, self.registry, self.llm, self.emit_fn, self.req = settings, registry, llm, emit, request
        self.fallback, self.llm_mode, self.sleep = MockLLM(), llm_mode, sleep
        self.policy = RecoveryPolicy(settings)
        allowed_sources = request.data_sources if request.data_sources is not None else list(SOURCE_TOOLS)
        self.permitted = set().union(*(SOURCE_TOOLS[x] for x in allowed_sources if x in SOURCE_TOOLS))
        self.max_iter = request.max_iterations or settings.max_iterations
        self.max_calls = request.max_tool_calls or settings.max_tool_calls
        self.state = AgentState(investigation_id=investigation_id, goal=request.goal, context=context)
        self._n = 0
        self._no_progress = 0
        self._budget_hit = False

    def emit(self, type: str, data: dict | None = None):
        self.emit_fn(type, data or {})

    def _llm(self, method: str, *args):
        try:
            return getattr(self.llm, method)(*args)
        except Exception as e:  # LLM outage / bad JSON must never break the investigation
            self.emit("llm_error", {"step": method, "error": f"{type(e).__name__}: {str(e)[:200]}", "fallback": "deterministic mock reasoning"})
            return getattr(self.fallback, method)(*args)

    # ------------------------------------------------------------------------------------------
    def run(self) -> dict:
        s = self.state
        self.emit("investigation_started", {"goal": s.goal, "llm_mode": self.llm_mode, "limits": {
            "max_iterations": self.max_iter, "max_tool_calls": self.max_calls, "max_retries": self.s.max_retries,
            "max_duration_s": self.s.max_duration_s, "permitted_tools": sorted(self.permitted)}})
        spec: GoalSpec = self._llm("parse_goal", s.goal, s.context, self.req.service)
        s.goal_spec = spec
        self.emit("goal_parsed", spec.model_dump())
        if spec.missing_info:
            self.emit("needs_input", {"questions": spec.missing_info})
            return {"status": "needs_input", "questions": spec.missing_info, "report": None}

        specs = [t for t in self.registry.specs() if t["name"] in self.permitted]
        self._add_tasks(self._llm("plan", spec, s.context, specs), "initial")
        self.emit("plan_created", {"tasks": [t.model_dump() for t in s.plan]})

        while True:
            reason = self._limit_reason()
            if reason:
                s.stop_reason = reason
                break
            task = self._next_task()
            if task is None:
                s.stop_reason = "plan_exhausted"
                break
            s.iterations += 1
            before = len(s.evidence)
            self._run_task(task)
            self._no_progress = 0 if len(s.evidence) > before else self._no_progress + 1
            if self._no_progress >= 3:
                s.stop_reason = "no_progress"
                break
            if self._budget_hit:
                s.stop_reason = "max_tool_calls"
                break
            if self._can_conclude():
                s.stop_reason = "evidence_sufficient"
                break
        for t in s.plan:
            if t.status in ("pending", "running"):
                t.status, t.skip_reason = "skipped", f"not executed: {s.stop_reason}"
                self.emit("task_skipped", {"task_id": t.id, "reason": t.skip_reason})
        self.emit("stopping", {"reason": s.stop_reason, "iterations": s.iterations, "tool_calls": s.tool_calls})

        hyps = self._llm("synthesize", s)
        s.hypotheses = analysis.validate_hypotheses(hyps, s.evidence)
        self.emit("hypotheses", {"hypotheses": [h.model_dump() for h in s.hypotheses]})
        report = build_report(s, self.req, self.llm_mode)
        self.emit("report_ready", {"root_cause": report["root_cause"], "severity": report["severity"]["level"]})
        return {"status": "completed", "report": report}

    # ------------------------------------------------------------------------------------------
    def _limit_reason(self) -> str | None:
        s = self.state
        if s.iterations >= self.max_iter:
            return "max_iterations"
        if s.tool_calls >= self.max_calls:
            return "max_tool_calls"
        if s.elapsed() >= self.s.max_duration_s:
            return "max_duration"
        return None

    def _can_conclude(self) -> bool:
        s = self.state
        done = sum(t.status == "done" for t in s.plan)
        if done < 4 or not any(t.status == "pending" for t in s.plan):
            return False
        return analysis.verified(analysis.analyze_evidence(s.evidence))

    def _add_tasks(self, tasks: list[Task], origin: str):
        s, idmap = self.state, {}
        existing = {fingerprint(t.tool, t.inputs) for t in s.plan if t.status != "failed"}
        for t in tasks:
            if len(s.plan) >= self.s.max_tasks:
                self.emit("task_rejected", {"tool": t.tool, "reason": "plan size limit reached"})
                break
            if not self.registry.has(t.tool):
                self.emit("task_rejected", {"tool": t.tool, "reason": "unknown tool"})
                continue
            fp = fingerprint(t.tool, t.inputs)
            if fp in existing:
                self.emit("task_rejected", {"tool": t.tool, "reason": "duplicate of an existing task (loop prevention)"})
                continue
            self._n += 1
            old = t.id
            t = t.model_copy(update={"id": f"T{self._n}", "origin": origin, "status": "pending",
                                     "depends_on": [idmap.get(d, d) for d in t.depends_on]})
            idmap[old] = t.id
            if t.tool not in self.permitted:
                t.status, t.skip_reason = "skipped", "tool not permitted by the selected data sources (policy)"
            existing.add(fp)
            s.plan.append(t)

    def _next_task(self) -> Task | None:
        s = self.state
        changed = True
        while changed:
            changed = False
            byid = {t.id: t for t in s.plan}
            for t in s.plan:
                if t.status != "pending":
                    continue
                deps = [byid.get(d) for d in t.depends_on]
                if any(d is None or d.status in ("failed", "skipped") for d in deps):
                    t.status, t.skip_reason = "skipped", "a dependency failed or was skipped"
                    self.emit("task_skipped", {"task_id": t.id, "reason": t.skip_reason})
                    changed = True
                elif all(d.status == "done" for d in deps):
                    return t
        for t in s.plan:  # pending but unsatisfiable (cycle) -> never loop
            if t.status == "pending":
                t.status, t.skip_reason = "skipped", "unsatisfiable dependencies"
        return None

    # ------------------------------------------------------------------------------------------
    def _run_task(self, task: Task):
        s = self.state
        fp = fingerprint(task.tool, task.inputs)
        if fp in s.executed_ok:
            task.status, task.skip_reason = "skipped", "duplicate action already executed successfully"
            self.emit("task_skipped", {"task_id": task.id, "reason": task.skip_reason})
            return
        task.status = "running"
        self.emit("task_started", {"task_id": task.id, "tool": task.tool, "description": task.description, "objective": task.objective})
        inputs, rs, attempt, rec_idx = dict(task.inputs), RecoveryState(), 1, []
        while True:
            if s.tool_calls >= self.max_calls:
                self._budget_hit = True
                task.status, task.result_summary = "failed", "tool-call budget exhausted"
                s.unresolved.append(f"{task.id} ({task.tool}) not completed: tool-call budget exhausted")
                return
            self.emit("tool_call", {"task_id": task.id, "tool": task.tool, "args": inputs, "attempt": attempt})
            res = self.registry.execute(task.tool, inputs, attempt)
            s.tool_calls += 1
            task.attempts += 1
            self.emit("tool_observation", {"task_id": task.id, "tool": task.tool, "ok": res.ok, "data": res.data,
                                           "error": res.error.model_dump() if res.error else None, "metadata": res.metadata})
            if res.ok:
                s.tool_ok += 1
            else:
                s.tool_failures.append({"task_id": task.id, "tool": task.tool, "attempt": attempt, "error_type": res.error.type,
                                        "message": res.error.message, "injected": bool(res.metadata.get("injected_fault")), "final": False})
            dec = self.policy.decide(task.tool, inputs, res, rs)
            if dec.action == "accept":
                break
            rec = {"task_id": task.id, "tool": task.tool, "attempt": attempt, "action": dec.action, "reason": dec.reason,
                   "delay_s": dec.delay, "new_inputs": dec.new_inputs, "outcome": "pending"}
            s.recoveries.append(rec)
            rec_idx.append(rec)
            self.emit("recovery", {k: v for k, v in rec.items() if k != "outcome"})
            if dec.action == "give_up":
                break
            self.sleep(dec.delay)
            inputs = dec.new_inputs if dec.new_inputs is not None else inputs
            attempt += 1

        empty = bool(res.ok and is_empty(task.tool, res.data))
        success = res.ok and not empty
        for r in rec_idx:
            r["outcome"] = "recovered" if success else "unrecovered"
        if res.ok:
            task.status = "done"
            s.executed_ok.add(fp)
            s.last_data[task.id] = res.data
            if task.tool == "log_analyzer" and res.data.get("parser_used"):
                s.last_parser = res.data["parser_used"]
            new_ev = extract_evidence(task, res.data, len(s.evidence) + 1) if not empty else []
            s.evidence.extend(new_ev)
            task.result_summary = "; ".join(e.summary for e in new_ev[:2]) or "no usable data returned"
            if new_ev:
                self.emit("evidence_collected", {"task_id": task.id, "evidence": [e.model_dump() for e in new_ev]})
        else:
            task.status = "failed"
            task.result_summary = f"{res.error.type}: {res.error.message}"
            s.unresolved.append(f"{task.id} ({task.tool}) failed after {task.attempts} attempt(s): {res.error.message}")
            for f in s.tool_failures:
                if f["task_id"] == task.id:
                    f["final"] = True
        if empty:
            s.unresolved.append(f"{task.id} ({task.tool}) returned no usable data")
        s.observations.append({"task_id": task.id, "tool": task.tool, "ok": success, "attempts": task.attempts})

        refl: Reflection = self._llm("reflect", s, task, res.model_dump(), empty)
        self._apply_reflection(task, refl)

    def _apply_reflection(self, task: Task, refl: Reflection):
        s = self.state
        by = {t.id: t for t in s.plan}
        for tid, upd in refl.modify_tasks.items():
            t = by.get(tid)
            if t and t.status == "pending" and isinstance(upd, dict):
                t.inputs = {**t.inputs, **upd}
        for tid in refl.skip_task_ids:
            t = by.get(tid)
            if t and t.status == "pending":
                t.status, t.skip_reason = "skipped", "skipped by reflection"
                self.emit("task_skipped", {"task_id": tid, "reason": t.skip_reason})
        n0 = len(s.plan)
        self._add_tasks(refl.new_tasks, "reflection")
        added = s.plan[n0:]
        s.reflections.append({"after_task": task.id, "assessment": refl.assessment, "notes": refl.notes})
        self.emit("reflection", {"after_task": task.id, "assessment": refl.assessment, "notes": refl.notes,
                                 "added_tasks": [t.model_dump() for t in added], "modified_tasks": refl.modify_tasks})

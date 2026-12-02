"""Agent-loop tests using deterministic FAKE tools (no files, no network, no LLM)."""
import json

import pytest
from pydantic import BaseModel

from app.agent.analysis import validate_hypotheses
from app.agent.controller import Controller
from app.agent.mock_llm import MockLLM
from app.agent.openai_llm import OpenAILLM
from app.schemas import Evidence, Hypothesis, InvestigationRequest, Task
from app.tools.base import Tool
from app.tools.log_analyzer import LogAnalyzerInput, LogAnalyzerOutput
from app.tools.deployment_inspector import DeploymentInput, DeploymentOutput
from app.tools.error_detector import ErrorDetectorInput, ErrorDetectorOutput
from app.tools.registry import ToolRegistry

CALLS = []


def fake(name, inp, out_fn):
    class T(Tool):
        description = f"fake {name}"
        input_model = inp
        output_model = type(out_fn({}))

        def run(self, a, ctx):
            CALLS.append((name, a.model_dump(mode="json")))
            return out_fn(a.model_dump(mode="json"))
    T.name = name
    return T()


def log_out(a):
    from app.tools.log_analyzer import ExceptionGroup
    return LogAnalyzerOutput(path=a.get("path", "x"), parser_used="json", total_lines=10, parsed_lines=10, parse_success_ratio=1.0, error_count=5,
                             top_exceptions=[ExceptionGroup(signature="boom", count=5, first_line=1, sample="boom", category="other", first_seen="2025-03-14T09:06:00Z", last_seen="2025-03-14T09:07:00Z")],
                             first_error_ts="2025-03-14T09:06:00Z", last_error_ts="2025-03-14T09:07:00Z")


def dep_out(a):
    return DeploymentOutput(total_records=1)


def det_out(a):
    return ErrorDetectorOutput(parser_used="json", total_errors=5)


@pytest.fixture
def fakes(settings):
    CALLS.clear()
    r = ToolRegistry(settings)
    r.register(fake("log_analyzer", LogAnalyzerInput, log_out))
    r.register(fake("deployment_inspector", DeploymentInput, dep_out))
    r.register(fake("error_pattern_detector", ErrorDetectorInput, det_out))
    return r


CTX = {"scenario": "fake", "service": "svc", "incident_time": "2025-03-14T09:20:00Z", "title": "t",
       "sources": {"logs": "logs/a.log", "deployments": "deployments/a.json"}}
GOAL = "Investigate why the service is failing and find the root cause."


def ctl(settings, reg, llm=None, ctx=CTX, **req):
    ev = []
    c = Controller(settings, reg, llm or MockLLM(), lambda t, d: ev.append((t, d)), InvestigationRequest(goal=GOAL, **req), dict(ctx), "INV-T", sleep=lambda s: None)
    return c, ev


def test_agent_replans_from_observations(settings, fakes):
    c, ev = ctl(settings, fakes)
    out = c.run()
    assert out["status"] == "completed"
    planned = [t for t in c.state.plan if t.origin == "initial"]
    added = [t for t in c.state.plan if t.origin == "reflection"]
    assert [t.tool for t in planned] == ["log_analyzer"]  # initial plan was just the log step
    assert {t.tool for t in added} == {"deployment_inspector", "error_pattern_detector"}  # added after seeing errors
    assert [n for n, _ in CALLS][0] == "log_analyzer"


def test_max_tool_calls_is_enforced(settings, fakes):
    c, _ = ctl(settings, fakes, max_tool_calls=2)
    c.run()
    assert len(CALLS) == 2 and c.state.stop_reason == "max_tool_calls"
    assert all(t.status != "pending" for t in c.state.plan)


def test_max_iterations_is_enforced(settings, fakes):
    c, _ = ctl(settings, fakes, max_iterations=1)
    c.run()
    assert c.state.iterations == 1 and c.state.stop_reason == "max_iterations"


class DupLLM(MockLLM):
    def plan(self, spec, context, tools):
        t = Task(id="a", description="d", tool="log_analyzer", inputs={"path": "logs/a.log"})
        return [t, t.model_copy(update={"id": "b"}), Task(id="c", description="ghost", tool="rm_rf", inputs={})]


def test_duplicate_and_unknown_tool_tasks_rejected(settings, fakes):
    c, ev = ctl(settings, fakes, llm=DupLLM())
    c.run()
    reasons = [d["reason"] for t, d in ev if t == "task_rejected"]
    assert any("duplicate" in r for r in reasons) and any("unknown tool" in r for r in reasons)
    assert [n for n, a in CALLS].count("log_analyzer") == 1


class CycleLLM(MockLLM):
    def plan(self, spec, context, tools):
        return [Task(id="a", description="d", tool="log_analyzer", inputs={"path": "a"}, depends_on=["b"]),
                Task(id="b", description="d", tool="deployment_inspector", inputs={"path": "b"}, depends_on=["a"])]


def test_cyclic_dependencies_cannot_loop(settings, fakes):
    c, _ = ctl(settings, fakes, llm=CycleLLM())
    assert c.run()["status"] == "completed" and CALLS == [] and c.state.stop_reason == "plan_exhausted"


def test_permissions_block_tools_the_llm_selects(settings, fakes):
    c, _ = ctl(settings, fakes, data_sources=["logs"])
    c.run()
    assert "deployment_inspector" not in [n for n, _ in CALLS]
    skipped = [t for t in c.state.plan if t.tool == "deployment_inspector"]
    assert skipped and all("not permitted" in (t.skip_reason or "") for t in skipped)


class BadArgsLLM(MockLLM):
    def plan(self, spec, context, tools):
        return [Task(id="a", description="d", tool="log_analyzer", inputs={"path": "x", "max_excerpts": 9999}),
                Task(id="b", description="d", tool="log_analyzer", inputs={"path": "logs/a.log"})]


def test_llm_supplied_invalid_arguments_are_rejected_by_schema_not_executed(settings, fakes):
    c, _ = ctl(settings, fakes, llm=BadArgsLLM())
    c.run()
    first = c.state.plan[0]
    assert first.status == "failed" and "max_excerpts" in first.result_summary and first.attempts == 1  # not retried
    assert c.state.tool_failures[0]["error_type"] == "validation_error"


class BrokenLLM:
    def __getattr__(self, name):
        def f(*a, **k):
            raise RuntimeError("LLM down")
        return f


def test_llm_failure_falls_back_instead_of_crashing(settings, fakes):
    c, ev = ctl(settings, fakes, llm=BrokenLLM())
    assert c.run()["status"] == "completed" and any(t == "llm_error" for t, _ in ev)


def test_needs_input_when_no_data_source(settings, fakes):
    c, ev = ctl(settings, fakes, ctx={**CTX, "sources": {}})
    out = c.run()
    assert out["status"] == "needs_input" and out["questions"] and CALLS == []


def test_unsupported_verified_claim_is_downgraded():
    ev = [Evidence(id="E1", task_id="T1", tool="log_analyzer", kind="x", summary="s"), Evidence(id="E2", task_id="T2", tool="log_analyzer", kind="x", summary="s")]
    h = validate_hypotheses([Hypothesis(category="a", statement="s", status="verified", confidence="high", supporting_evidence=["E1", "E2"]),
                             Hypothesis(category="b", statement="s", status="verified", confidence="high", supporting_evidence=["E99"]),
                             Hypothesis(category="c", statement="s", status="suspected", supporting_evidence=[])], ev)
    by = {x.category: x for x in h}
    assert by["a"].status == "suspected" and by["a"].downgraded_from == "verified"  # one tool only
    assert by["b"].status == "unverified" and by["c"].status == "unverified"  # invented / missing evidence


class FakeClient:
    def __init__(self, replies):
        self.replies = list(replies)
        self.chat = type("c", (), {"completions": self})()

    def create(self, **kw):
        msg = type("m", (), {"content": self.replies.pop(0)})()
        return type("r", (), {"choices": [type("ch", (), {"message": msg})()]})()


def test_openai_adapter_parses_json_and_retries_invalid_json(settings):
    llm = OpenAILLM(settings, FakeClient(["not json", json.dumps({"service": "svc", "symptoms": ["http_5xx"], "missing_info": ["invented"]})]))
    spec = llm.parse_goal(GOAL, CTX)
    assert spec.symptoms == ["http_5xx"] and spec.missing_info == []  # LLM cannot invent blockers when sources exist


def test_openai_hypothesis_overclaim_is_downgraded_end_to_end(settings, fakes):
    class Overclaim(MockLLM):
        def synthesize(self, state):
            return [Hypothesis(category="bad_deployment", statement="It was the deploy", status="verified", confidence="high", supporting_evidence=["E1"])]
    c, _ = ctl(settings, fakes, llm=Overclaim())
    r = c.run()["report"]
    assert r["hypotheses"][0]["status"] == "suspected" and r["verified_findings"] == [] and "NOT verified" in r["final_conclusion"]

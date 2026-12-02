import json

import pytest
from fastapi.testclient import TestClient

from app.agent.report import to_markdown
from app.main import create_app
from app.schemas import FailureRule, InvestigationRequest
from tests.conftest import GT, wait_done

GOAL = "Investigate the incident, find the root cause, verify it with evidence and recommend a fix."
RANK = {"verified": 3, "suspected": 2, "inconclusive": 1, "unverified": 0}


def investigate(svc, scenario, **kw):
    inv = svc.create(InvestigationRequest(goal=GOAL, scenario=scenario, **kw))
    return svc.run(inv)["report"]


@pytest.mark.parametrize("scenario", sorted(GT))
def test_scenario_matches_ground_truth(svc, scenario):
    gt, r = GT[scenario], investigate(svc, scenario)
    top = r["hypotheses"][0]
    verified = [h for h in r["hypotheses"] if h["status"] == "verified"]
    if gt["expect_verified"]:
        assert r["root_cause"]["category"] == gt["expected_root_cause"] and r["root_cause"]["status"] == "verified"
    else:  # must NOT over-claim
        assert not verified and top["status"] in gt["acceptable_statuses"]
        assert "NOT verified" in r["final_conclusion"] or "No root cause" in r["final_conclusion"]
    assert r["stop_reason"] in ("plan_exhausted", "evidence_sufficient")
    assert r["stats"]["tool_calls"] <= 24


def test_every_non_trivial_hypothesis_has_traceable_evidence(svc):
    r = investigate(svc, "db_connection_failure")
    ids = {e["id"] for e in r["evidence"]}
    for h in r["hypotheses"]:
        if h["status"] in ("verified", "suspected"):
            assert h["supporting_evidence"] and set(h["supporting_evidence"]) <= ids


def test_conflicting_evidence_is_surfaced(svc):
    r = investigate(svc, "conflicting_evidence")
    dep = next(h for h in r["hypotheses"] if h["category"] == "bad_deployment")
    assert dep["status"] == "inconclusive" and dep["contradicting_evidence"]


def test_log_parse_failure_recovers_with_generic_parser(svc):
    r = investigate(svc, "log_parsing_failure")
    rec = [x for x in r["recovery_attempts"] if x["tool"] == "log_analyzer"]
    assert rec and rec[0]["action"] == "retry_modified" and rec[0]["outcome"] == "recovered"
    assert any(f["error_type"] == "parse_error" for f in r["tool_failures"])
    assert r["root_cause"]["category"] == "bad_deployment"


@pytest.mark.parametrize("rule,expect_recovered", [
    (FailureRule(tool="log_analyzer", mode="timeout", times=1), True),
    (FailureRule(tool="log_analyzer", mode="timeout", times=1), True),
    (FailureRule(tool="log_analyzer", mode="malformed", times=1), True),
    (FailureRule(tool="log_analyzer", mode="empty", times=1), True),
    (FailureRule(tool="log_analyzer", mode="parse_exception", times=1), True),
    (FailureRule(tool="deployment_inspector", mode="temporary_failure", times=2), True),
    (FailureRule(tool="log_analyzer", mode="timeout", times=10), False),
])
def test_injected_failures_are_recovered_or_reported(svc, rule, expect_recovered):
    r = investigate(svc, "bad_deploy_http500", failure_injection=[rule])
    assert r["recovery_attempts"]
    if expect_recovered:
        assert all(x["outcome"] == "recovered" for x in r["recovery_attempts"])
        assert r["root_cause"]["category"] == "bad_deployment"
    else:  # budget exhausted: honest outcome, no guessing
        assert any(t["tool"] == "log_analyzer" and t["status"] == "failed" for t in r["plan"]) and r["unresolved_issues"]
        assert all(x["outcome"] == "unrecovered" for x in r["recovery_attempts"] if x["tool"] == "log_analyzer")
        assert not (r["root_cause"] and r["root_cause"]["status"] == "verified" and r["root_cause"]["category"] != "bad_deployment")
        assert r["stats"]["tool_calls"] <= 24


def test_api_timeout_scenario_uses_tcp_fallback(svc, demo):
    svc.settings.max_retries = 1
    r = investigate(svc, "unknown_root_cause", failure_injection=[FailureRule(tool="api_health_checker", mode="timeout", times=2)])
    acts = [x["action"] for x in r["recovery_attempts"] if x["tool"] == "api_health_checker"]
    assert acts == ["retry", "retry_modified"]
    assert any(e["kind"] == "api_status" and e["facts"]["mode"] == "tcp" for e in r["evidence"])


def test_report_has_required_sections_and_markdown(svc):
    r = investigate(svc, "bad_deploy_http500")
    for k in ["investigation_id", "original_goal", "incident_summary", "plan", "completed_tasks", "hypotheses", "verified_findings", "evidence",
              "timeline", "tools_used", "tool_failures", "recovery_attempts", "unresolved_issues", "severity", "recommendations", "limitations", "final_conclusion"]:
        assert k in r, k
    md = to_markdown(r)
    assert md.startswith("# Incident Investigation Report") and "## Evidence" in md and "## Limitations" in md
    assert "sk-test" not in json.dumps(r)  # secrets never reach the report


def test_http_api_roundtrip(settings):
    c = TestClient(create_app(settings))
    assert c.get("/api/health").json() == {"status": "ok"}
    assert len(c.get("/api/scenarios").json()) == 8 and len(c.get("/api/tools").json()) == 6
    assert c.post("/api/investigations", json={"goal": "short"}).status_code == 422
    assert c.post("/api/investigations", json={"goal": GOAL, "scenario": "nope"}).status_code == 404
    assert c.post("/api/investigations", json={"goal": GOAL, "scenario": "../etc"}).status_code == 422
    assert c.post("/api/investigations", json={"goal": GOAL, "llm_mode": "openai", "scenario": "latency_spike"}).status_code == 400  # no key
    inv = c.post("/api/investigations", json={"goal": GOAL, "scenario": "auth_failure_spike"}).json()["id"]
    done = wait_done(c, inv)
    assert done["status"] == "completed" and done["report"]["root_cause"]["category"] == "auth_failure_spike"
    ev = c.get(f"/api/investigations/{inv}/events").json()["events"]
    types = [e["type"] for e in ev]
    assert types[0] == "investigation_started" and {"plan_created", "tool_call", "tool_observation", "reflection", "report_ready"} <= set(types)
    assert c.get(f"/api/investigations/{inv}/events?after={ev[-1]['id']}").json()["events"] == []
    assert c.get(f"/api/investigations/{inv}/report?format=md").text.startswith("# Incident")
    assert c.get(f"/api/investigations/{inv}/report").json()["investigation_id"] == inv
    assert c.get("/api/stats").json()["completed"] == 1 and len(c.get("/api/investigations").json()) == 1
    assert c.get("/api/investigations/INV-NOPE").status_code == 404


def test_needs_input_flow(settings):
    c = TestClient(create_app(settings))
    inv = c.post("/api/investigations", json={"goal": GOAL}).json()["id"]
    d = wait_done(c, inv)
    assert d["status"] == "needs_input" and c.get(f"/api/investigations/{inv}/report").status_code == 409

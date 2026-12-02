#!/usr/bin/env python3
"""Synthetic benchmark. Runs every scenario (and injected-failure variants) against sample_data/ground_truth.json.
RESULTS ARE ON SYNTHETIC DATA ONLY and say nothing about real-world accuracy.
Usage:  python benchmark.py            (writes ../docs/benchmark_results.md and .json)"""
import json
import sys
import tempfile
import time
from pathlib import Path

from app.config import PROJECT_DIR, Settings
from app.database.db import Database
from app.demo_endpoints import start_demo_server
from app.schemas import FailureRule, InvestigationRequest
from app.services.investigation_service import InvestigationService

GT = json.loads((PROJECT_DIR / "sample_data" / "ground_truth.json").read_text())
GOAL = "Investigate the incident, find the root cause, verify it with evidence and recommend a fix."
INJECT = [("bad_deploy_http500", FailureRule(tool="log_analyzer", mode="timeout")),
          ("db_connection_failure", FailureRule(tool="database_health_checker", mode="temporary_failure", times=2)),
          ("latency_spike", FailureRule(tool="metrics_analyzer", mode="malformed")),
          ("memory_exhaustion", FailureRule(tool="log_analyzer", mode="empty")),
          ("auth_failure_spike", FailureRule(tool="log_analyzer", mode="parse_exception")),
          ("unknown_root_cause", FailureRule(tool="api_health_checker", mode="timeout", times=3))]


def judge(sc, r):
    gt, top = GT[sc], r["hypotheses"][0]
    verified = [h for h in r["hypotheses"] if h["status"] == "verified"]
    if gt["expect_verified"]:
        correct = bool(r["root_cause"]) and r["root_cause"]["category"] == gt["expected_root_cause"] and r["root_cause"]["status"] == "verified"
        false_pos = any(h["category"] != gt["expected_root_cause"] for h in verified)
    else:
        correct = not verified and top["status"] in gt["acceptable_statuses"]
        false_pos = bool(verified)
    got = {f"exception_group:{e['facts']['category']}" if e["kind"] == "exception_group"
           else f"metric_anomaly:{e['facts']['name']}" if e["kind"] == "metric_anomaly" else e["kind"] for e in r["evidence"]}
    exp = set(gt["expected_evidence"])
    return correct, false_pos, len(exp & got) / len(exp)


def main():
    srv, base = start_demo_server()
    s = Settings(db_path=Path(tempfile.mkdtemp()) / "b.db", demo_base_url=base, backoff_base_s=0.0)
    svc = InvestigationService(s, Database(s.db_path))
    rows = []

    def run(sc, label, inj=None):
        t = time.time()
        inv = svc.create(InvestigationRequest(goal=GOAL, scenario=sc, failure_injection=[inj] if inj else None))
        res = svc.run(inv)
        r = res["report"]
        ok, fp, cov = judge(sc, r)
        rows.append({"scenario": sc, "run": label, "completed": res["status"] == "completed", "correct": ok, "false_positive": fp, "coverage": cov,
                     "unresolved": bool(r["unresolved_issues"]) or r["root_cause"] is None, "stop": r["stop_reason"], **r["stats"], "wall_s": round(time.time() - t, 2)})

    for sc in GT:
        run(sc, "baseline")
    for sc, rule in INJECT:
        run(sc, f"inject:{rule.tool}:{rule.mode}", rule)
    srv.shutdown()

    base_rows = [x for x in rows if x["run"] == "baseline"]
    inj_rows = [x for x in rows if x["run"] != "baseline"]
    pct = lambda a, b: f"{100 * a / b:.0f}%" if b else "n/a"  # noqa: E731
    calls, succ = sum(x["tool_calls"] for x in rows), sum(x["tool_successes"] for x in rows)
    rec_a, rec_s = sum(x["recoveries_attempted"] for x in rows), sum(x["recoveries_succeeded"] for x in rows)
    summary = {
        "tool_execution_success_rate": pct(succ, calls), "recovery_success_rate": pct(rec_s, rec_a),
        "investigation_completion_rate": pct(sum(x["completed"] for x in rows), len(rows)),
        "root_cause_accuracy_baseline": pct(sum(x["correct"] for x in base_rows), len(base_rows)),
        "root_cause_accuracy_with_injected_failures": pct(sum(x["correct"] for x in inj_rows), len(inj_rows)),
        "false_positive_rate": pct(sum(x["false_positive"] for x in rows), len(rows)),
        "evidence_coverage": f"{100 * sum(x['coverage'] for x in base_rows) / len(base_rows):.0f}%",
        "avg_tool_calls_per_investigation": round(calls / len(rows), 1),
        "avg_duration_s": round(sum(x["duration_s"] for x in rows) / len(rows), 2),
        "unresolved_investigation_rate": pct(sum(x["unresolved"] for x in rows), len(rows)),
        "runs": len(rows)}
    out = Path(PROJECT_DIR / "docs")
    (out / "benchmark_results.json").write_text(json.dumps({"summary": summary, "rows": rows}, indent=2))
    md = ["# Synthetic benchmark results", "", "> **Synthetic data only.** 8 generated scenarios + 6 failure-injection variants, mock (rule-based) reasoning mode. "
          "These numbers show the agent loop behaves as designed on controlled fixtures; they are NOT a claim about real-world accuracy. "
          "Note the fixtures and the rule engine were written by the same author, so ~100% here is expected and mostly validates plumbing, recovery and the no-over-claiming rules; "
          "a real LLM or real logs would score lower.", "",
          "| Metric | Value |", "|---|---|"] + [f"| {k.replace('_', ' ')} | {v} |" for k, v in summary.items()]
    md += ["", "| Scenario | Run | Correct | FP | Evidence cov. | Calls | Recoveries (ok/total) | Stop |", "|---|---|---|---|---|---|---|---|"]
    md += [f"| {x['scenario']} | {x['run']} | {'yes' if x['correct'] else 'NO'} | {'yes' if x['false_positive'] else 'no'} | {x['coverage']:.0%} | {x['tool_calls']} | {x['recoveries_succeeded']}/{x['recoveries_attempted']} | {x['stop']} |" for x in rows]
    (out / "benchmark_results.md").write_text("\n".join(md) + "\n")
    print("\n".join(md))


if __name__ == "__main__":
    sys.exit(main())

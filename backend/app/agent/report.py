"""Structured report: machine-readable JSON dict + human-readable Markdown."""
from __future__ import annotations

from datetime import datetime, timezone

from . import analysis
from .evidence import tag

REMEDIATION = {
    "db_connection_failure": ["Check the database host/port and restart or fail over the database service.", "Review connection-pool size, leaks and timeouts; add retry with backoff and a circuit breaker.", "Add alerting on pool saturation and connection errors."],
    "bad_deployment": ["Roll back to the previous release, then fix the defect in the changed files listed in the evidence.", "Add a pre-deploy check for required configuration and a canary/health gate in the release pipeline."],
    "memory_exhaustion": ["Restart affected instances to restore service; raise the memory limit as a stop-gap.", "Capture a heap snapshot to find the leak; add memory alerts below the kill threshold."],
    "latency_degradation": ["Inspect the slow query/dependency named in the logs (indexes, locks, saturation).", "Add timeouts, caching or load-shedding toward the slow dependency."],
    "auth_failure_spike": ["Check signing-key/secret rotation and expiry across all instances.", "Verify identity-provider configuration; consider a grace window for old keys."],
    "cpu_saturation": ["Profile CPU usage and scale out/up while investigating hot paths."],
    "undetermined": ["Collect more data: debug logging, request tracing, per-request IDs, and longer metric history.", "Re-run the investigation with additional data sources."],
}


def _timeline(state) -> list[dict]:
    items = [{"timestamp": e.timestamp, "event": e.summary, "evidence_id": e.id} for e in state.evidence if e.timestamp]
    ts = state.context.get("incident_time")
    if ts:
        items.append({"timestamp": ts, "event": "Incident reported / reference time", "evidence_id": None})
    return sorted(items, key=lambda x: x["timestamp"])


def build_report(state, req, llm_mode: str) -> dict:
    hyps = state.hypotheses
    top = hyps[0] if hyps else None
    root = {"category": top.category, "status": top.status, "statement": top.statement} if top and top.status in ("verified", "suspected") else None
    sev = analysis.assess_severity(state.evidence)
    tools_used: dict[str, int] = {}
    for o in state.observations:
        tools_used[o["tool"]] = tools_used.get(o["tool"], 0) + 1
    recs = state.recoveries
    stats = {"tool_calls": state.tool_calls, "tool_successes": state.tool_ok, "tool_failures": len(state.tool_failures),
             "recoveries_attempted": len(recs), "recoveries_succeeded": sum(r["outcome"] == "recovered" for r in recs),
             "tasks_total": len(state.plan), "tasks_done": sum(t.status == "done" for t in state.plan),
             "tasks_failed": sum(t.status == "failed" for t in state.plan), "tasks_skipped": sum(t.status == "skipped" for t in state.plan),
             "iterations": state.iterations, "duration_s": round(state.elapsed(), 2), "evidence_items": len(state.evidence)}
    cat = top.category if root else "undetermined"
    verified = [h for h in hyps if h.status == "verified"]
    limitations = ["All input data is SYNTHETIC; results do not demonstrate real-world accuracy.",
                   analysis.CONF_NOTE, "Metric baselines use the first third of the supplied window; a window that starts mid-incident weakens anomaly detection.",
                   "Deployment correlation shows timing, not causation, unless corroborated by a before/after error comparison."]
    if llm_mode == "mock":
        limitations.append("Run in mock mode: reasoning came from a deterministic rule engine, not a language model.")
    if state.unresolved:
        limitations.append("Some tasks failed or returned no data; see unresolved issues.")
    if root and root["status"] == "verified":
        conclusion = f"Root cause verified ({root['category']}): {root['statement']}"
    elif root:
        conclusion = f"Most likely cause (NOT verified, {root['status']}): {root['statement']} More evidence is needed to confirm."
    else:
        conclusion = "No root cause could be established from the available evidence. This is reported honestly rather than guessing."
    return {
        "investigation_id": state.investigation_id, "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "original_goal": state.goal, "llm_mode": llm_mode, "stop_reason": state.stop_reason,
        "incident_summary": {**(state.goal_spec.model_dump() if state.goal_spec else {}), "scenario": state.context.get("scenario"), "title": state.context.get("title")},
        "plan": [t.model_dump() for t in state.plan], "completed_tasks": [t.model_dump() for t in state.plan if t.status == "done"],
        "root_cause": root, "hypotheses": [h.model_dump() for h in hyps],
        "verified_findings": [{"hypothesis_id": h.id, "category": h.category, "statement": h.statement, "evidence": h.supporting_evidence} for h in verified],
        "evidence": [e.model_dump() for e in state.evidence], "timeline": _timeline(state), "tools_used": tools_used,
        "tool_failures": state.tool_failures, "recovery_attempts": recs, "reflections": state.reflections,
        "unresolved_issues": state.unresolved, "severity": sev, "recommendations": REMEDIATION.get(cat, REMEDIATION["undetermined"]),
        "limitations": limitations, "final_conclusion": conclusion, "stats": stats,
        "charts": {"error_buckets": next((d["buckets"] for d in state.last_data.values() if isinstance(d, dict) and "buckets" in d and d["buckets"]), [])},
    }


def to_markdown(r: dict) -> str:
    L = [f"# Incident Investigation Report: {r['investigation_id']}", "",
         f"**Goal:** {r['original_goal']}", "", f"**Conclusion:** {r['final_conclusion']}", "",
         f"**Severity:** {r['severity']['level']} ({r['severity']['rationale']})  ",
         f"**Mode:** {r['llm_mode']} | **Stop reason:** {r['stop_reason']} | **Generated:** {r['generated_at']}", "", "## Incident summary"]
    s = r["incident_summary"]
    L += [f"- Service: {s.get('service')}", f"- Symptoms: {', '.join(s.get('symptoms', []))}", f"- Timeframe: {s.get('timeframe')}", f"- Data sources: {', '.join(s.get('data_sources', []))}", "", "## Root-cause hypotheses"]
    for h in r["hypotheses"]:
        L += [f"### {h['id']} [{h['status'].upper()}] {h['category']} (confidence: {h['confidence']})", h["statement"], f"- Rationale: {h['rationale']}",
              f"- Supporting evidence: {', '.join(h['supporting_evidence']) or 'none'}", f"- Contradicting evidence: {', '.join(h['contradicting_evidence']) or 'none'}", ""]
    L += ["## Evidence"] + [f"- **{e['id']}** ({e['tool']}, {e['timestamp'] or 'n/a'}) {e['summary']}" + (f" _[{e['source']}]_" if e.get("source") else "") for e in r["evidence"]]
    L += ["", "## Timeline"] + [f"- {t['timestamp']}: {t['event']}" + (f" ({t['evidence_id']})" if t["evidence_id"] else "") for t in r["timeline"]]
    L += ["", "## Investigation plan and execution", "| Task | Tool | Status | Attempts | Result |", "|---|---|---|---|---|"]
    L += [f"| {t['id']} | {t['tool']} | {t['status']} | {t['attempts']} | {(t['result_summary'] or t['skip_reason'] or '')[:90]} |" for t in r["plan"]]
    L += ["", "## Tools used", ", ".join(f"{k} x{v}" for k, v in r["tools_used"].items()) or "none", "", "## Tool failures"]
    L += [f"- {f['task_id']} {f['tool']} attempt {f['attempt']}: {f['error_type']} - {f['message']}" + (" (injected)" if f["injected"] else "") for f in r["tool_failures"]] or ["- none"]
    L += ["", "## Recovery attempts"] + ([f"- {x['task_id']} {x['tool']}: **{x['action']}** - {x['reason']} -> {x['outcome']}" for x in r["recovery_attempts"]] or ["- none"])
    L += ["", "## Unresolved issues"] + ([f"- {u}" for u in r["unresolved_issues"]] or ["- none"])
    L += ["", "## Recommended remediation"] + [f"- {x}" for x in r["recommendations"]]
    L += ["", "## Limitations"] + [f"- {x}" for x in r["limitations"]]
    st = r["stats"]
    L += ["", "## Execution statistics", f"{st['tool_calls']} tool calls, {st['tool_failures']} failures, {st['recoveries_attempted']} recovery attempts ({st['recoveries_succeeded']} succeeded), {st['duration_s']}s."]
    return "\n".join(L) + "\n"

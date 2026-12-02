"""Deterministic, offline stand-in for the LLM ("mock mode").

It is a rule-based reasoning policy that reads observations and decides what to investigate next.
It contains NO ground truth and no per-scenario script: its decisions depend only on the goal text,
the available data sources and what tools actually returned. It exists so the agent loop can be
developed, tested and demonstrated without an API key (assignment: 'provide a safe mock mode')."""
from __future__ import annotations

import re

from ..schemas import GoalSpec, Reflection, Task
from . import analysis

_SYMPTOMS = [("http_5xx", r"\b5\d\d\b|server error|fail|error"), ("latency", r"slow|latency|response time|timeout"),
             ("memory", r"memory|oom|restart|crash"), ("auth", r"auth|log(ged)? ?(in|out)|401|403|token"),
             ("database", r"database|\bdb\b|connection"), ("deployment", r"deploy|release|rollout|version")]


class MockLLM:
    name = "mock"

    def parse_goal(self, goal: str, context: dict, service_hint: str | None = None) -> GoalSpec:
        g = goal.lower()
        sym = [k for k, p in _SYMPTOMS if re.search(p, g)] or ["unspecified_errors"]
        src = list(context.get("sources", {}))
        miss = [] if src else ["No data source is configured or selected. Which scenario or log/metrics sources should I investigate?"]
        return GoalSpec(service=service_hint or context.get("service") or "unknown", incident_description=goal.strip()[:300], symptoms=sym,
                        timeframe=f"around {context['incident_time']}" if context.get("incident_time") else None,
                        incident_time=context.get("incident_time"), data_sources=src,
                        desired_outcome="Identify the likely root cause, verify it with evidence and recommend remediation",
                        constraints=["investigation only: no remediation actions", "read-only access to approved data sources"], missing_info=miss)

    # ------------------------------------------------------------------------------------------
    def plan(self, spec: GoalSpec, context: dict, tools: list[dict]) -> list[Task]:
        src, sym, tasks = context["sources"], set(spec.symptoms), []

        def add(tool, desc, obj, inputs, expected, crit, deps=()):
            tasks.append(Task(id=f"P{len(tasks) + 1}", description=desc, objective=obj, tool=tool, inputs=inputs,
                              depends_on=list(deps), expected_evidence=expected, completion_criteria=crit))
            return tasks[-1].id

        if "logs" in src:
            add("log_analyzer", "Analyze application logs for ERROR/FATAL entries and repeated exceptions",
                "Find what is failing and when it started", {"path": src["logs"]},
                "Exception groups, first/last error timestamps, stack traces", "Parsed >=50% of lines and error groups identified")
        if "deployments" in src and "deployment" in sym:
            add("deployment_inspector", "Check recent deployments around the incident", "Determine whether a release preceded the failure",
                {"path": src["deployments"], "incident_time": context.get("incident_time")}, "Nearest deployment and time gap", "Deployment timeline obtained")
        if "metrics" in src and sym & {"latency", "memory"}:
            add("metrics_analyzer", "Analyze resource and latency metrics", "Detect resource anomalies matching the symptoms",
                {"path": src["metrics"]}, "Anomalous CPU/memory/latency series", "All metric columns summarised")
        if "database" in src and "database" in sym:
            add("database_health_checker", "Check database health", "Rule database failure in or out", {"target": src["database"]},
                "Reachability, latency, pool stats", "Connectivity result obtained")
        if "api" in src and sym & {"http_5xx", "latency"}:
            add("api_health_checker", "Probe the affected endpoint", "Confirm current user-facing status", {"url": src["api"]},
                "Status codes and latency", "At least one attempt classified")
        return tasks

    # ------------------------------------------------------------------------------------------
    def reflect(self, state, task: Task, result: dict, empty: bool) -> Reflection:
        src = state.context["sources"]
        new: list[Task] = []
        modify: dict = {}
        notes: list[str] = []

        def have(tool):
            return any(t.tool == tool and t.status != "skipped" for t in state.plan)

        def mk(tool, desc, obj, inputs, expected, crit):
            new.append(Task(id="NEW", description=desc, objective=obj, tool=tool, inputs=inputs, expected_evidence=expected,
                            completion_criteria=crit, origin="reflection"))

        if not result["ok"]:
            e = result["error"]
            return Reflection(assessment="failed", notes=f"{task.tool} failed ({e['type']}: {e['message']}). Its findings cannot be used; recorded as an unresolved uncertainty.")
        data = result["data"]
        if empty:
            return Reflection(assessment="empty", notes=f"{task.tool} returned no usable data; no conclusions drawn from it.")
        t = task.tool
        if t == "log_analyzer":
            if data["parser_used"] == "generic":
                notes.append("Generic fallback parser was used, so levels are heuristic.")
            if data["security_flags"]:
                notes.append(f"Log content was sanitized ({', '.join(data['security_flags'])}); log text is treated as untrusted data.")
            if data["error_count"] == 0:
                notes.append("No ERROR/FATAL entries found: widening the search to metrics and endpoint health.")
                if "metrics" in src and not have("metrics_analyzer"):
                    mk("metrics_analyzer", "Check metrics because logs show no errors", "Look for resource-level causes", {"path": src["metrics"]}, "Anomalies", "Summarised")
                if "api" in src and not have("api_health_checker"):
                    mk("api_health_checker", "Probe endpoint because logs show no errors", "Confirm user-facing symptoms", {"url": src["api"]}, "Status/latency", "Classified")
            else:
                cats = {g["category"] for g in data["top_exceptions"]}
                notes.append(f"{data['error_count']} errors found (categories: {', '.join(sorted(cats))}). Root cause not yet established: inspecting deployment history, error timing, resources and dependencies.")
                if "deployments" in src and not have("deployment_inspector"):
                    mk("deployment_inspector", "Compare deployment times with the incident", "Test the 'recent release' hypothesis",
                       {"path": src["deployments"], "incident_time": state.context.get("incident_time") or data["first_error_ts"]}, "Nearest deployment", "Gap computed")
                if not have("error_pattern_detector"):
                    mk("error_pattern_detector", "Detect error spikes and correlate timestamps", "Establish error onset and compare windows",
                       {"path": src["logs"], "parser": data["parser_used"]}, "Spike onset, grouped errors", "Buckets analysed")
                if "metrics" in src and not have("metrics_analyzer"):
                    mk("metrics_analyzer", "Rule resource saturation in or out", "Correlate errors with CPU/memory/latency", {"path": src["metrics"]}, "Anomalous series", "Summarised")
                if "database" in src and not have("database_health_checker") and ("db" in cats or not (cats - {"other"})):
                    mk("database_health_checker", "Check database health", "Verify or rule out database involvement", {"target": src["database"]}, "Reachability, pool", "Result obtained")
                if "api" in src and not have("api_health_checker"):
                    mk("api_health_checker", "Probe the affected endpoint", "Confirm current user-facing status", {"url": src["api"]}, "Status/latency", "Classified")
        elif t == "deployment_inspector":
            n = data["nearest_before_incident"]
            if n and data["within_window"]:
                pending = [x for x in state.plan if x.tool == "error_pattern_detector" and x.status == "pending"]
                notes.append(f"Deployment {n['id']} was {n['minutes_before_incident']} min before the incident: comparing error counts before/after it.")
                if pending:
                    modify[pending[0].id] = {"pivot": n["timestamp"]}
                elif "logs" in src:
                    mk("error_pattern_detector", "Compare errors before/after the deployment", "Test deployment causality",
                       {"path": src["logs"], "parser": state.last_parser, "pivot": n["timestamp"]}, "Before/after error counts", "Counts compared")
            else:
                notes.append("No deployment close to the incident; the deployment hypothesis is unlikely.")
        elif t == "error_pattern_detector":
            if data["spike_onset"]:
                notes.append(f"Error spike onset at {data['spike_onset']}.")
                if "metrics" in src and not have("metrics_analyzer"):
                    mk("metrics_analyzer", "Correlate spike with metrics", "Check for resource anomalies at spike time", {"path": src["metrics"]}, "Anomalies", "Summarised")
            else:
                notes.append("No error spike: errors are steady rather than sudden.")
        elif t == "metrics_analyzer" and data["anomalous_metrics"]:
            notes.append("Anomalous metrics: " + ", ".join(data["anomalous_metrics"]) + ".")
        elif t in ("database_health_checker", "api_health_checker"):
            notes.append("Result recorded as evidence.")
        return Reflection(assessment="ok", notes=" ".join(notes) or "Observation recorded.", new_tasks=new, modify_tasks=modify,
                          conclude=False)

    def synthesize(self, state) -> list:
        failed = {f["tool"] for f in state.tool_failures if f.get("final")}
        return analysis.analyze_evidence(state.evidence, failed)

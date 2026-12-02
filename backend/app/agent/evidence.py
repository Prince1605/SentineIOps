"""Deterministic conversion of tool observations into traceable Evidence items."""
from __future__ import annotations

from ..schemas import Evidence, Task


def extract_evidence(task: Task, data: dict, next_n: int) -> list[Evidence]:
    out: list[Evidence] = []

    def add(kind, summary, facts, ts=None, source=None):
        out.append(Evidence(id=f"E{next_n + len(out)}", task_id=task.id, tool=task.tool, kind=kind, summary=summary,
                            facts=facts, timestamp=ts, source=source))

    t = task.tool
    if t == "log_analyzer":
        path = data.get("path")
        if data["error_count"] > 0:
            add("error_window", f"{data['error_count']} ERROR/FATAL entries between {data['first_error_ts']} and {data['last_error_ts']} "
                f"(parser={data['parser_used']}, parsed {data['parse_success_ratio']:.0%} of lines)",
                {k: data[k] for k in ("error_count", "first_error_ts", "last_error_ts", "parser_used", "parse_success_ratio")},
                data["first_error_ts"], path)
        for g in data["top_exceptions"][:3]:
            add("exception_group", f"[{g['category']}] x{g['count']}: {g['sample'][:110]}", dict(g), g["first_seen"], f"{path}:L{g['first_line']}")
    elif t == "deployment_inspector":
        n = data["nearest_before_incident"]
        if n:
            add("deployment_proximity",
                f"Deployment {n['id']} (v{n['version']}, commit {n['commit']}) was {n['minutes_before_incident']} min before reference time "
                f"{data['incident_time_used']}; within {data['window_minutes']}-min window: {data['within_window']}",
                {"deployment": n, "minutes_before_reference": n["minutes_before_incident"], "within_window": data["within_window"],
                 "reference_time": data["incident_time_used"]}, n["timestamp"], "deployment records")
        else:
            add("no_recent_deployment", "No deployment records precede the incident time", {}, None, "deployment records")
    elif t == "error_pattern_detector":
        if data["spikes"]:
            s = data["spikes"][0]
            add("error_spike", f"Error spike starting {s['start']}: {s['errors']} errors per {data['bucket_minutes']}-min bucket vs baseline {data['baseline_per_bucket']:.1f}",
                {"onset": data["spike_onset"], "peak": data["peak_errors"], "baseline": data["baseline_per_bucket"], "ratio": s["ratio"],
                 "top_signatures": s["top_signatures"]}, data["spike_onset"])
        else:
            add("no_error_spike", f"No error spike: steady ~{data['baseline_per_bucket']:.1f} errors per bucket ({data['total_errors']} total)",
                {"baseline": data["baseline_per_bucket"], "total_errors": data["total_errors"]})
        if data["pivot"]:
            p = data["pivot"]
            add("pivot_comparison", f"Errors in {p['window_minutes']} min before {p['pivot']}: {p['before_errors']}; after: {p['after_errors']}",
                {"pivot": p["pivot"], "before": p["before_errors"], "after": p["after_errors"], "window_minutes": p["window_minutes"]}, p["pivot"])
    elif t == "metrics_analyzer":
        for m in data["metrics"]:
            if m["anomalous"]:
                add("metric_anomaly", f"{m['name']}: baseline {m['baseline_median']} -> peak {m['max']} ({m['trend']}); "
                    f"{m['violations']} threshold violations; sustained anomaly from {m['anomaly_onset'] or m['first_violation']}",
                    dict(m), m["anomaly_onset"] or m["first_violation"], "metrics csv")
        if data["normal_metrics"]:
            add("metrics_normal", "Within normal range: " + ", ".join(data["normal_metrics"]), {"metrics": data["normal_metrics"]})
    elif t == "database_health_checker":
        pool = data["pool"]
        add("db_status", f"Database '{data['target']}' reachable={data['reachable']}"
            + (f", avg latency {data['latency_ms_avg']} ms" if data["reachable"] else f" ({data['error']})")
            + (f"; pool {pool['in_use']}/{pool['max']} in use, {pool['waiting']} waiting" if pool else ""),
            {k: data[k] for k in ("reachable", "latency_ms_avg", "pool_exhausted", "pool", "error")})
    elif t == "api_health_checker":
        add("api_status", f"Endpoint classified '{data['classification']}': statuses {data['status_counts']}, timeouts {data['timeouts']}, avg {data['avg_ms']} ms",
            {k: data[k] for k in ("classification", "status_counts", "timeouts", "avg_ms", "mode")}, None, data["url"])
    return out


def tag(e: Evidence) -> str:
    if e.kind == "exception_group":
        return f"exception_group:{e.facts.get('category')}"
    if e.kind == "metric_anomaly":
        return f"metric_anomaly:{e.facts.get('name')}"
    return e.kind

"""Deterministic evidence rules: the ONLY place a hypothesis can earn 'verified'.
Verified = >=2 independent tools support it and nothing in the evidence contradicts it."""
from __future__ import annotations

from ..schemas import Evidence, Hypothesis

RANK = {"verified": 3, "suspected": 2, "inconclusive": 1, "unverified": 0}
CONF_NOTE = "Confidence is a heuristic label derived from evidence agreement, not a calibrated probability."


def analyze_evidence(ev: list[Evidence], failed_tools: frozenset[str] | set[str] = frozenset()) -> list[Hypothesis]:
    def of(kind, pred=lambda e: True):
        return [e for e in ev if e.kind == kind and pred(e)]

    def ids(es):
        return [e.id for e in es]

    def n_tools(es):
        return len({e.tool for e in es})

    hyps: list[Hypothesis] = []

    def add(cat, stmt, status, sup, con, why, onset=None):
        conf = "high" if status == "verified" else ("medium" if status == "suspected" and len(sup) >= 2 else "low")
        hyps.append(Hypothesis(category=cat, statement=stmt, status=status, confidence=conf, supporting_evidence=ids(sup),
                               contradicting_evidence=ids(con), rationale=why, onset=onset))

    # --- database -------------------------------------------------------------------------------
    g = of("exception_group", lambda e: e.facts["category"] == "db")
    bad = of("db_status", lambda e: (not e.facts["reachable"]) or e.facts["pool_exhausted"])
    ok = of("db_status", lambda e: e.facts["reachable"] and not e.facts["pool_exhausted"])
    if g or bad:
        sup = g + bad
        if g and bad:
            add("db_connection_failure", "The database became unreachable / its connection pool was exhausted, causing request failures.",
                "verified", sup, [], "Application logs show database connection errors AND the independent database health check confirms unavailability or pool exhaustion.", g[0].timestamp)
        elif g and ok:
            add("db_connection_failure", "Logs report database errors, but the database currently looks healthy.", "inconclusive", g, ok,
                "The database check passed now; the errors may have been transient or caused elsewhere.", g[0].timestamp)
        else:
            why = "Only one source points to the database."
            if "database_health_checker" in failed_tools:
                why += " The database check could not be completed, so it is not independently verified."
            add("db_connection_failure", "Database connectivity problems may be causing the failures.", "suspected", sup, [], why, (sup[0].timestamp))

    # --- deployment -----------------------------------------------------------------------------
    prox = of("deployment_proximity", lambda e: e.facts["within_window"])
    if prox:
        piv = of("pivot_comparison")
        sup, con, status = list(prox), [], "suspected"
        why = "A deployment shortly precedes the incident (temporal correlation only)."
        if piv:
            f = piv[-1].facts
            if f["after"] >= 5 and f["after"] >= 3 * max(f["before"], 1):
                sup += piv
                sup += of("error_window")
                status = "verified" if n_tools(sup) >= 2 else "suspected"
                why = "Errors are near-absent before the deployment and surge right after it, matching the deployment timing."
            elif f["before"] > 0 and f["before"] >= 0.5 * f["after"]:
                con += piv
                status = "inconclusive"
                why = "Errors were already occurring at a comparable rate BEFORE the deployment, which contradicts it being the cause."
        d = prox[0].facts["deployment"]
        add("bad_deployment", f"Deployment {d['id']} (v{d['version']}, commit {d['commit']}) introduced the failure.", status, sup, con, why, prox[0].timestamp)

    # --- memory ---------------------------------------------------------------------------------
    mem = of("metric_anomaly", lambda e: e.facts["name"] == "memory_percent" and e.facts["violations"] > 0)
    mg = of("exception_group", lambda e: e.facts["category"] == "memory")
    if mem or mg:
        norm = of("metrics_normal", lambda e: "memory_percent" in e.facts["metrics"])
        if mem and mg:
            add("memory_exhaustion", "The process exhausted memory (leak or undersized limit) and was killed/restarted.", "verified", mem + mg, [],
                "Memory metric climbs past its threshold AND logs contain out-of-memory/heap errors.", (mem[0].timestamp))
        elif mg and norm:
            add("memory_exhaustion", "Logs mention memory errors but memory metrics look normal.", "inconclusive", mg, norm, "Sources disagree.", mg[0].timestamp)
        else:
            add("memory_exhaustion", "Memory pressure may be involved.", "suspected", mem + mg, [], "Only one source points to memory.", (mem + mg)[0].timestamp)

    # --- latency --------------------------------------------------------------------------------
    lat = of("metric_anomaly", lambda e: e.facts["name"] == "latency_p95_ms")
    lg = of("exception_group", lambda e: e.facts["category"] == "latency")
    slow = of("api_status", lambda e: e.facts["classification"] in ("slow", "timeout"))
    if lat or lg:
        sup = lat + lg + slow
        if lat and (lg or slow):
            add("latency_degradation", "A slow dependency/query degraded response times and caused upstream timeouts.", "verified", sup, [],
                "Latency metric shows a sustained spike AND logs/endpoint probes show slow queries, timeouts or slow responses.", (lat or lg)[0].timestamp)
        else:
            add("latency_degradation", "Response-time degradation (possibly a symptom of another fault).", "suspected", sup, [],
                "Supported by a single source; may be a symptom rather than the root cause.", sup[0].timestamp)

    # --- auth -----------------------------------------------------------------------------------
    ag = of("exception_group", lambda e: e.facts["category"] == "auth")
    sp = of("error_spike")
    if ag:
        if sp:
            add("auth_failure_spike", "Authentication tokens are being rejected (e.g. signing-key mismatch/rotation or expiry), causing a spike of auth failures.",
                "verified", ag + sp, [], "Auth-related errors dominate the logs AND the error-pattern analysis shows a spike starting at the same time.", sp[0].timestamp)
        else:
            add("auth_failure_spike", "Authentication failures are present.", "suspected", ag, [], "No independent confirmation of a spike.", ag[0].timestamp)

    # --- cpu ------------------------------------------------------------------------------------
    cpu = of("metric_anomaly", lambda e: e.facts["name"] == "cpu_percent" and e.facts["violations"] > 0)
    if cpu:
        add("cpu_saturation", "CPU saturation is degrading the service.", "suspected", cpu, [],
            "Seen in metrics only; no corroborating log or probe evidence ties it to the errors.", cpu[0].timestamp)

    if not any(h.status in ("verified", "suspected") for h in hyps):
        hyps.append(Hypothesis(category="undetermined", statement="The collected evidence does not establish a root cause.", status="inconclusive",
                               confidence="low", rationale="No hypothesis reached 'suspected' or better. Stating this explicitly is preferable to guessing."))
    return rank(hyps)


def rank(hyps: list[Hypothesis]) -> list[Hypothesis]:
    hyps = sorted(hyps, key=lambda h: (-RANK[h.status], -len(h.supporting_evidence)))
    for i, h in enumerate(hyps, 1):
        h.id = f"H{i}"
    return hyps


def validate_hypotheses(hyps: list[Hypothesis], ev: list[Evidence]) -> list[Hypothesis]:
    """Deterministic guard applied to ANY hypothesis list (including LLM-written ones)."""
    by = {e.id: e for e in ev}
    for h in hyps:
        h.supporting_evidence = [i for i in h.supporting_evidence if i in by]
        h.contradicting_evidence = [i for i in h.contradicting_evidence if i in by]
        orig = h.status
        st = h.status
        if st == "verified" and (len({by[i].tool for i in h.supporting_evidence}) < 2 or h.contradicting_evidence):
            st = "inconclusive" if h.contradicting_evidence else "suspected"
        if st in ("verified", "suspected") and not h.supporting_evidence:
            st = "unverified"
        if st != orig:
            h.downgraded_from = orig
            h.rationale += f" [Downgraded from '{orig}': evidence rules for '{orig}' were not met.]"
        h.status = st
        if st == "verified":
            h.confidence = "high"
        elif h.confidence == "high":
            h.confidence = "medium" if st == "suspected" else "low"
    return rank(hyps)


def verified(hyps: list[Hypothesis]) -> bool:
    return any(h.status == "verified" for h in hyps)


def assess_severity(ev: list[Evidence]) -> dict:
    score, why = 0, []

    def bump(n, reason):
        nonlocal score
        score += n
        why.append(reason)

    for e in ev:
        if e.kind == "error_window":
            c = e.facts["error_count"]
            if c >= 500:
                bump(2, f"{c} error entries")
            elif c >= 100:
                bump(1, f"{c} error entries")
        elif e.kind == "db_status" and (not e.facts["reachable"] or e.facts["pool_exhausted"]):
            bump(2, "database unreachable/pool exhausted")
        elif e.kind == "api_status" and e.facts["classification"] in ("server_error", "unreachable", "timeout"):
            bump(1, f"endpoint {e.facts['classification']}")
        elif e.kind == "metric_anomaly" and e.facts["violations"] > 0:
            bump(1, f"{e.facts['name']} threshold violated")
        elif e.kind == "error_spike":
            bump(1, "error spike")
    level = "critical" if score >= 5 else "high" if score >= 4 else "medium" if score >= 2 else "low"
    return {"level": level, "score": score, "rationale": ", ".join(why) or "little evidence of user-facing impact",
            "note": "Rule-based severity estimate from collected evidence; confirm against business impact."}

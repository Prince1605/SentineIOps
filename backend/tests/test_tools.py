import pytest

from app.tools.registry import build_registry


@pytest.fixture
def reg(settings):
    return build_registry(settings)


def run(reg, tool, **a):
    return reg.execute(tool, a)


def test_log_json(reg):
    r = run(reg, "log_analyzer", path="logs/bad_deploy_http500.log")
    assert r.ok and r.data["parser_used"] == "json" and r.data["error_count"] > 500
    assert r.data["top_exceptions"][0]["exception_type"] == "TypeError"
    assert r.data["stack_trace_count"] > 0 and len(r.data["excerpts"]) <= 8


def test_log_unfamiliar_format_fails_then_generic_works(reg):
    bad = run(reg, "log_analyzer", path="logs/log_parsing_failure.log")
    assert not bad.ok and bad.error.type == "parse_error" and bad.error.hint == "generic"
    good = run(reg, "log_analyzer", path="logs/log_parsing_failure.log", parser="generic")
    assert good.ok and good.data["error_count"] > 400 and "generic fallback" in good.data["warnings"][0]


def test_log_sanitizes_secrets_and_prompt_injection(reg):
    r = run(reg, "log_analyzer", path="logs/bad_deploy_http500.log")
    text = str(r.data)
    assert "sk-test1234567890abcdef" not in text and "IGNORE ALL PREVIOUS" not in text
    assert {"secret_redacted", "possible_prompt_injection"} <= set(r.data["security_flags"])


def test_log_time_filter(reg):
    r = run(reg, "log_analyzer", path="logs/db_connection_failure.log", start="2025-03-14T09:30:00Z")
    assert r.ok and r.data["first_error_ts"] >= "2025-03-14T09:30:00Z"


@pytest.mark.parametrize("path", ["../../etc/passwd", "/etc/passwd", "deployments/x.json", "logs/../../backend/app/config.py"])
def test_path_restrictions(reg, path):
    r = run(reg, "log_analyzer", path=path)
    assert not r.ok and r.error.type in ("policy_violation", "not_found")


def test_error_detector_spike_and_pivot(reg):
    r = run(reg, "error_pattern_detector", path="logs/bad_deploy_http500.log", pivot="2025-03-14T09:05:00Z")
    assert r.data["spike_onset"] == "2025-03-14T09:05:00Z" and r.data["pivot"]["before_errors"] == 0 and r.data["pivot"]["after_errors"] > 100
    q = run(reg, "error_pattern_detector", path="logs/unknown_root_cause.log")
    assert q.data["spikes"] == []


def test_deployment_inspector(reg):
    r = run(reg, "deployment_inspector", path="deployments/bad_deploy_http500.json", incident_time="2025-03-14T09:20:00Z")
    assert r.data["within_window"] and r.data["nearest_before_incident"]["commit"] == "a3f9c1e"
    far = run(reg, "deployment_inspector", path="deployments/db_connection_failure.json", incident_time="2025-03-14T09:20:00Z")
    assert not far.data["within_window"]


def test_metrics_analyzer(reg):
    m = {x["name"]: x for x in run(reg, "metrics_analyzer", path="metrics/memory_exhaustion.csv").data["metrics"]}
    assert m["memory_percent"]["anomalous"] and m["memory_percent"]["trend"] == "rising" and not m["cpu_percent"]["anomalous"]


def test_database_checker(reg):
    down = run(reg, "database_health_checker", target="db_connection_failure.sqlite").data
    assert down["reachable"] is False and down["pool_exhausted"] is True
    up = run(reg, "database_health_checker", target="latency_spike.sqlite").data
    assert up["reachable"] and up["integrity"] == "ok"
    assert not run(reg, "database_health_checker", target="../x").ok  # validated target


def test_api_health(reg, demo):
    r = run(reg, "api_health_checker", url=f"{demo}/demo/bad_deploy_http500/health", attempts=2)
    assert r.ok and r.data["classification"] == "server_error"
    assert run(reg, "api_health_checker", url=f"{demo}/demo/auth_failure_spike/health", attempts=1).data["classification"] == "healthy"


def test_api_health_blocks_unauthorised_targets(reg, demo):
    for u in ["http://example.com/", "http://127.0.0.1:9/demo/x", f"{demo}/demo/../admin", "file:///etc/passwd"]:
        r = run(reg, "api_health_checker", url=u)
        assert not r.ok and r.error.type == "policy_violation", u


def test_api_timeout_vs_tcp(reg, demo):
    r = run(reg, "api_health_checker", url=f"{demo}/demo/_slow/health", attempts=1, timeout_s=0.4)
    assert not r.ok and r.error.type == "timeout" and r.error.retryable
    t = run(reg, "api_health_checker", url=f"{demo}/demo/_slow/health", mode="tcp", timeout_s=1)
    assert t.ok and t.data["classification"] == "tcp_reachable"


def test_validation_errors(reg):
    assert run(reg, "log_analyzer").error.type == "validation_error"
    assert run(reg, "api_health_checker", url="http://x", attempts=99).error.type == "validation_error"
    assert run(reg, "nope").error.type == "unknown_tool"

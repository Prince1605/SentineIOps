from app.agent.recovery import RecoveryPolicy, RecoveryState
from app.schemas import ToolErrorInfo, ToolResult


def err(t, hint=None, retry=True):
    return ToolResult(tool="x", ok=False, error=ToolErrorInfo(type=t, message="m", retryable=retry, hint=hint))


def test_timeout_retries_are_bounded_with_exponential_backoff(settings):
    settings.backoff_base_s, settings.max_retries = 0.5, 2
    p, st, d = RecoveryPolicy(settings), RecoveryState(), []
    for _ in range(3):
        d.append(p.decide("metrics_analyzer", {}, err("timeout"), st))
    assert [x.action for x in d] == ["retry", "retry", "give_up"] and [x.delay for x in d[:2]] == [0.5, 1.0]


def test_api_timeout_falls_back_to_tcp(settings):
    p, st = RecoveryPolicy(settings), RecoveryState()
    acts = [p.decide("api_health_checker", {"url": "u"}, err("timeout"), st) for _ in range(4)]
    assert [a.action for a in acts] == ["retry", "retry", "retry_modified", "give_up"] and acts[2].new_inputs["mode"] == "tcp"


def test_parse_error_switches_parser_once(settings):
    p, st = RecoveryPolicy(settings), RecoveryState()
    a = p.decide("log_analyzer", {"path": "p"}, err("parse_error", "generic", False), st)
    assert a.action == "retry_modified" and a.new_inputs["parser"] == "generic"
    assert p.decide("log_analyzer", {"path": "p", "parser": "generic"}, err("parse_error", "generic", False), st).action == "give_up"


def test_non_recoverable_errors_are_not_retried(settings):
    p = RecoveryPolicy(settings)
    for t in ("validation_error", "policy_violation", "not_found"):
        assert p.decide("log_analyzer", {}, err(t, retry=False), RecoveryState()).action == "give_up"


def test_empty_result_widens_time_window_then_gives_up(settings):
    empty = ToolResult(tool="log_analyzer", ok=True, data={"parsed_lines": 0})
    p, st = RecoveryPolicy(settings), RecoveryState()
    a = p.decide("log_analyzer", {"path": "p", "start": "2025-01-01T00:00:00Z"}, empty, st)
    assert a.action == "retry_modified" and "start" not in a.new_inputs
    assert p.decide("log_analyzer", {"path": "p"}, empty, st).action == "retry"
    assert p.decide("log_analyzer", {"path": "p"}, empty, st).action == "give_up"

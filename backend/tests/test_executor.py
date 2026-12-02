import time

from pydantic import BaseModel

from app.schemas import FailureRule, StrictOut
from app.testing.failure_injection import FailureInjector
from app.tools.base import Tool
from app.tools.registry import ToolRegistry, build_registry


class In(BaseModel):
    x: int = 1


class Out(StrictOut):
    y: int = 0


class Slow(Tool):
    name, description, input_model, output_model = "slow", "slow", In, Out

    def run(self, a, ctx):
        time.sleep(1)
        return {"y": 1}


class Bad(Tool):
    name, description, input_model, output_model = "bad", "bad", In, Out

    def run(self, a, ctx):
        return {"y": "nope", "extra": 1}


class Boom(Tool):
    name, description, input_model, output_model = "boom", "boom", In, Out

    def run(self, a, ctx):
        raise RuntimeError("kaput")


def test_timeout_malformed_and_crash_become_structured_errors(settings):
    settings.tool_timeout_s = 0.2
    r = ToolRegistry(settings)
    for t in (Slow(), Bad(), Boom()):
        r.register(t)
    assert r.execute("slow", {}).error.type == "timeout"
    assert r.execute("bad", {}).error.type == "malformed_output"
    b = r.execute("boom", {})
    assert b.error.type == "internal_error" and "kaput" in b.error.message


def test_duplicate_tool_registration_rejected(settings):
    r = ToolRegistry(settings)
    r.register(Boom())
    try:
        r.register(Boom())
        assert False
    except ValueError:
        pass


def test_failure_injection_modes(settings):
    inj = FailureInjector([FailureRule(tool="metrics_analyzer", mode=m) for m in ("timeout", "malformed", "empty", "parse_exception", "temporary_failure")])
    reg = build_registry(settings, inj)
    kinds = [reg.execute("metrics_analyzer", {"path": "metrics/latency_spike.csv"}) for _ in range(5)]
    assert [k.error.type if k.error else "ok-empty" for k in kinds] == ["timeout", "malformed_output", "ok-empty", "parse_error", "temporary_failure"]
    assert kinds[2].data["rows"] == 0
    assert reg.execute("metrics_analyzer", {"path": "metrics/latency_spike.csv"}).ok  # rules exhausted -> real tool
    assert len(inj.fired) == 5

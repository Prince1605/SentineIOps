"""Registry: schema validation, timeout, output validation, structured results, optional fault hook."""
from __future__ import annotations

import time
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FutTimeout

from pydantic import ValidationError

from ..config import Settings
from ..schemas import ToolErrorInfo, ToolResult
from .base import Tool, ToolContext, ToolError


class ToolRegistry:
    def __init__(self, settings: Settings, fault_injector=None):
        self.settings = settings
        self.ctx = ToolContext(settings)
        self.fault_injector = fault_injector  # testing-only hook, see app/testing/failure_injection.py
        self._tools: dict[str, Tool] = {}

    def register(self, tool: Tool) -> None:
        if tool.name in self._tools:
            raise ValueError(f"duplicate tool {tool.name}")
        self._tools[tool.name] = tool

    def names(self) -> list[str]:
        return list(self._tools)

    def has(self, name: str) -> bool:
        return name in self._tools

    def specs(self) -> list[dict]:
        return [t.spec() for t in self._tools.values()]

    def _err(self, tool: str, t0: float, attempt: int, type: str, msg: str, retryable=False, hint=None) -> ToolResult:
        return ToolResult(tool=tool, ok=False, error=ToolErrorInfo(type=type, message=msg, retryable=retryable, hint=hint),
                          metadata={"duration_ms": round((time.perf_counter() - t0) * 1000, 1), "attempt": attempt})

    def execute(self, name: str, raw_args: dict, attempt: int = 1) -> ToolResult:
        t0 = time.perf_counter()
        tool = self._tools.get(name)
        if tool is None:
            return self._err(name, t0, attempt, "unknown_tool", f"no such tool: {name}")
        try:
            args = tool.input_model.model_validate(raw_args or {})
        except ValidationError as e:
            msg = "; ".join(f"{'.'.join(map(str, x['loc']))}: {x['msg']}" for x in e.errors()[:4])
            return self._err(name, t0, attempt, "validation_error", msg)
        fault = self.fault_injector.next_fault(name) if self.fault_injector else None
        try:
            if fault in ("timeout", "parse_exception", "temporary_failure"):  # simulated, never reaches the tool
                raise {"timeout": ToolError("timeout", "[injected] tool timed out", True),
                       "parse_exception": ToolError("parse_error", "[injected] parser raised an exception", False, "generic"),
                       "temporary_failure": ToolError("temporary_failure", "[injected] transient failure", True)}[fault]
            if fault == "malformed":
                out = {"unexpected": "garbage"}
            elif fault == "empty":
                out = tool.output_model()
            else:
                pool = ThreadPoolExecutor(max_workers=1)
                fut = pool.submit(tool.run, args, self.ctx)
                try:
                    out = fut.result(timeout=self.settings.tool_timeout_s)
                except FutTimeout:
                    raise ToolError("timeout", f"tool exceeded {self.settings.tool_timeout_s}s", True)
                finally:
                    pool.shutdown(wait=False)
            try:
                data = tool.output_model.model_validate(out).model_dump(mode="json")
            except ValidationError:
                raise ToolError("malformed_output", "tool returned data that violates its output schema", True)
            return ToolResult(tool=name, ok=True, data=data,
                              metadata={"duration_ms": round((time.perf_counter() - t0) * 1000, 1), "attempt": attempt,
                                        "injected_fault": fault})
        except ToolError as e:
            r = self._err(name, t0, attempt, e.type, e.message, e.retryable, e.hint)
            r.metadata["injected_fault"] = fault
            return r
        except Exception as e:  # defensive: a buggy tool must never crash the agent
            return self._err(name, t0, attempt, "internal_error", f"{type(e).__name__}: {e}", True)


def build_registry(settings: Settings, fault_injector=None) -> ToolRegistry:
    from .api_health import ApiHealthChecker
    from .database_checker import DatabaseHealthChecker
    from .deployment_inspector import DeploymentInspector
    from .error_detector import ErrorPatternDetector
    from .log_analyzer import LogAnalyzer
    from .metrics_analyzer import MetricsAnalyzer

    reg = ToolRegistry(settings, fault_injector)
    for t in (LogAnalyzer(), ErrorPatternDetector(), DeploymentInspector(), MetricsAnalyzer(), ApiHealthChecker(), DatabaseHealthChecker()):
        reg.register(t)
    return reg

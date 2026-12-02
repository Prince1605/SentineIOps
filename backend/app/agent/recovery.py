"""Explicit, bounded recovery strategies. Decisions are deterministic policy, not LLM output."""
from __future__ import annotations

from dataclasses import dataclass, field

from ..config import Settings
from ..schemas import ToolResult

NON_RECOVERABLE = {"validation_error", "policy_violation", "not_found", "unknown_tool"}
TRANSIENT = {"timeout", "temporary_failure", "internal_error", "unreachable"}


@dataclass
class Decision:
    action: str  # accept | retry | retry_modified | give_up
    delay: float = 0.0
    new_inputs: dict | None = None
    reason: str = ""


@dataclass
class RecoveryState:
    retries: int = 0
    mods: set = field(default_factory=set)
    empty_retries: int = 0


def is_empty(tool: str, d: dict) -> bool:
    return {"log_analyzer": lambda: d["parsed_lines"] == 0, "error_pattern_detector": lambda: not d["buckets"],
            "metrics_analyzer": lambda: d["rows"] == 0, "api_health_checker": lambda: not d["attempts"],
            "database_health_checker": lambda: not d["target"], "deployment_inspector": lambda: d["total_records"] == 0}.get(tool, lambda: False)()


class RecoveryPolicy:
    def __init__(self, settings: Settings):
        self.s = settings

    def _backoff(self, n: int) -> float:
        return round(self.s.backoff_base_s * (2 ** n), 3)

    def decide(self, tool: str, inputs: dict, res: ToolResult, st: RecoveryState) -> Decision:
        if res.ok:
            if not is_empty(tool, res.data):
                return Decision("accept")
            if tool in ("log_analyzer", "error_pattern_detector") and (inputs.get("start") or inputs.get("end")) and "widen_window" not in st.mods:
                st.mods.add("widen_window")
                return Decision("retry_modified", 0, {k: v for k, v in inputs.items() if k not in ("start", "end")},
                                "empty result inside a time filter: retry without the time filter")
            if st.empty_retries < 1:
                st.empty_retries += 1
                return Decision("retry", self._backoff(0), None, "empty result: retry once in case of a transient read problem")
            return Decision("give_up", reason="result still empty after retry: recorded as unresolved, not guessed")
        e = res.error
        if e.type in NON_RECOVERABLE:
            return Decision("give_up", reason=f"{e.type} is not recoverable by retrying")
        if e.type == "parse_error":
            if e.hint == "generic" and inputs.get("parser") != "generic" and "parser_generic" not in st.mods:
                st.mods.add("parser_generic")
                return Decision("retry_modified", 0, {**inputs, "parser": "generic"}, "parser failed: switch to the tolerant generic parser and re-validate")
            return Decision("give_up", reason="no alternative parser left")
        limit = 1 if e.type == "malformed_output" else self.s.max_retries
        if (e.type in TRANSIENT or e.type == "malformed_output") and st.retries < limit:
            st.retries += 1
            return Decision("retry", self._backoff(st.retries - 1), None, f"{e.type}: bounded retry {st.retries}/{limit} with exponential backoff")
        if tool == "api_health_checker" and e.type == "timeout" and inputs.get("mode") != "tcp" and "tcp" not in st.mods:
            st.mods.add("tcp")
            return Decision("retry_modified", 0, {**inputs, "mode": "tcp", "attempts": 1},
                            "HTTP retries exhausted: check reachability via TCP to tell 'hung' from 'down'")
        return Decision("give_up", reason=f"{e.type}: retry budget exhausted")

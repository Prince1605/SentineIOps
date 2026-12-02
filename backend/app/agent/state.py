from __future__ import annotations

import time
from dataclasses import dataclass, field

from ..schemas import Evidence, GoalSpec, Hypothesis, Task


@dataclass
class AgentState:
    investigation_id: str
    goal: str
    context: dict
    goal_spec: GoalSpec | None = None
    plan: list[Task] = field(default_factory=list)
    evidence: list[Evidence] = field(default_factory=list)
    observations: list[dict] = field(default_factory=list)
    tool_failures: list[dict] = field(default_factory=list)
    recoveries: list[dict] = field(default_factory=list)
    reflections: list[dict] = field(default_factory=list)
    hypotheses: list[Hypothesis] = field(default_factory=list)
    unresolved: list[str] = field(default_factory=list)
    executed_ok: set = field(default_factory=set)
    last_data: dict = field(default_factory=dict)
    tool_calls: int = 0
    tool_ok: int = 0
    iterations: int = 0
    stop_reason: str = ""
    started: float = field(default_factory=time.monotonic)
    last_parser: str = "auto"

    def elapsed(self) -> float:
        return time.monotonic() - self.started

"""Controlled failure injection. Entirely separate from production tool code: the registry only calls
`next_fault(tool_name)`; the tools themselves know nothing about it."""
from __future__ import annotations

import threading

from ..schemas import FailureRule


class FailureInjector:
    def __init__(self, rules: list[FailureRule]):
        self._rules = [[r.tool, r.mode, r.times] for r in rules]
        self._lock = threading.Lock()
        self.fired: list[dict] = []

    def next_fault(self, tool: str) -> str | None:
        with self._lock:
            for r in self._rules:
                if r[0] == tool and r[2] > 0:
                    r[2] -= 1
                    self.fired.append({"tool": tool, "mode": r[1]})
                    return r[1]
        return None

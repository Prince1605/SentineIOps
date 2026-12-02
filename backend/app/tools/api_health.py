from __future__ import annotations

import json
import socket
import time
import urllib.error
import urllib.request
from typing import Literal
from urllib.parse import urlparse

from pydantic import BaseModel, Field

from ..schemas import StrictOut
from .base import Tool, ToolError
from .security import url_allowed

SLOW_MS = 1000.0


class ApiHealthInput(BaseModel):
    url: str
    attempts: int = Field(3, ge=1, le=5)
    timeout_s: float = Field(3.0, gt=0, le=10)
    mode: Literal["http", "tcp"] = Field("http", description="'tcp' only checks that the port accepts connections")
    expected_keys: list[str] = []


class Attempt(StrictOut):
    n: int
    status: int | None = None
    elapsed_ms: float
    outcome: Literal["ok", "http_error", "timeout", "unreachable"]
    error: str | None = None


class ApiHealthOutput(StrictOut):
    mode: str = "http"
    url: str = ""
    attempts: list[Attempt] = []
    status_counts: dict[str, int] = {}
    timeouts: int = 0
    avg_ms: float | None = None
    max_ms: float | None = None
    classification: str = "unknown"
    unexpected_structure: bool = False
    notes: list[str] = []


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


class ApiHealthChecker(Tool):
    name = "api_health_checker"
    description = ("Probe an explicitly allow-listed HTTP endpoint several times: status codes, latency, timeouts, "
                   "response structure. Distinguishes timeout / unreachable / server error. mode='tcp' is an alternative reachability check.")
    input_model, output_model = ApiHealthInput, ApiHealthOutput

    def run(self, a: ApiHealthInput, ctx):
        if not url_allowed(a.url, ctx.settings.api_prefixes()):
            raise ToolError("policy_violation", "URL is not an authorised test target")
        u = urlparse(a.url)
        if a.mode == "tcp":
            return self._tcp(a, u)
        opener = urllib.request.build_opener(_NoRedirect)
        atts, structure_bad = [], False
        for n in range(1, a.attempts + 1):
            t = time.perf_counter()
            status = err = None
            outcome = "ok"
            try:
                with opener.open(urllib.request.Request(a.url, headers={"User-Agent": "SentinelOps/1.0"}), timeout=a.timeout_s) as r:
                    status, body = r.status, r.read(65536)
                    structure_bad |= self._structure_bad(body, a.expected_keys)
            except urllib.error.HTTPError as e:
                status, outcome = e.code, "http_error"
                structure_bad |= self._structure_bad(e.read(65536), a.expected_keys)
            except (socket.timeout, TimeoutError):
                outcome, err = "timeout", "request timed out"
            except urllib.error.URLError as e:
                if isinstance(e.reason, (socket.timeout, TimeoutError)):
                    outcome, err = "timeout", "request timed out"
                else:
                    outcome, err = "unreachable", str(e.reason)[:120]
            ms = round((time.perf_counter() - t) * 1000, 1)
            atts.append(Attempt(n=n, status=status, elapsed_ms=ms, outcome=outcome, error=err))
        if all(x.outcome == "timeout" for x in atts):
            raise ToolError("timeout", f"all {len(atts)} attempts timed out after {a.timeout_s}s", True)
        counts: dict[str, int] = {}
        for x in atts:
            if x.status is not None:
                counts[str(x.status)] = counts.get(str(x.status), 0) + 1
        resp = [x.elapsed_ms for x in atts if x.status is not None]
        n_to = sum(x.outcome == "timeout" for x in atts)
        bad = sum(1 for x in atts if x.status is None or x.status >= 400)
        if all(x.outcome == "unreachable" for x in atts):
            cls = "unreachable"
        elif bad == 0:
            cls = "slow" if resp and sum(resp) / len(resp) > SLOW_MS else "healthy"
        elif bad < len(atts):
            cls = "intermittent"
        elif n_to:
            cls = "timeout"
        elif any(x.status and x.status >= 500 for x in atts):
            cls = "server_error"
        else:
            cls = "client_error"
        return ApiHealthOutput(mode="http", url=a.url, attempts=atts, status_counts=counts, timeouts=n_to,
                               avg_ms=round(sum(resp) / len(resp), 1) if resp else None, max_ms=max(resp) if resp else None,
                               classification=cls, unexpected_structure=structure_bad)

    @staticmethod
    def _structure_bad(body: bytes, keys: list[str]) -> bool:
        if not keys:
            return False
        try:
            o = json.loads(body)
        except ValueError:
            return True
        return not isinstance(o, dict) or any(k not in o for k in keys)

    @staticmethod
    def _tcp(a: ApiHealthInput, u) -> ApiHealthOutput:
        port = u.port or (443 if u.scheme == "https" else 80)
        t = time.perf_counter()
        try:
            with socket.create_connection((u.hostname, port), timeout=a.timeout_s):
                ok, err = True, None
        except OSError as e:
            ok, err = False, str(e)[:120]
        ms = round((time.perf_counter() - t) * 1000, 1)
        return ApiHealthOutput(mode="tcp", url=a.url, attempts=[Attempt(n=1, elapsed_ms=ms, outcome="ok" if ok else "unreachable", error=err)],
                               avg_ms=ms, max_ms=ms, classification="tcp_reachable" if ok else "tcp_unreachable",
                               notes=["TCP connect only: says nothing about HTTP health"])

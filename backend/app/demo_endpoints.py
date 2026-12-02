"""Simulated service endpoints for the synthetic scenarios (used by the API Health Checker).
These are NOT part of the agent or its tools; they stand in for the 'broken service' being investigated."""
from __future__ import annotations

import itertools
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

# scenario -> (status, delay_seconds, intermittent)
BEHAVIOUR = {
    "db_connection_failure": (503, 0.0, False),
    "bad_deploy_http500": (500, 0.0, False),
    "latency_spike": (200, 1.1, False),
    "memory_exhaustion": (200, 0.2, False),
    "auth_failure_spike": (200, 0.0, False),
    "log_parsing_failure": (500, 0.0, False),
    "conflicting_evidence": (502, 0.0, True),
    "unknown_root_cause": (500, 0.0, True),
    "_slow": (200, 3.0, False),
}
_counters: dict[str, itertools.count] = {}
_lock = threading.Lock()


def demo_response(scenario: str) -> tuple[int, dict, float] | None:
    b = BEHAVIOUR.get(scenario)
    if b is None:
        return None
    status, delay, intermittent = b
    with _lock:
        n = next(_counters.setdefault(scenario, itertools.count()))
    if intermittent and n % 2 == 1:
        status = 200
    return status, {"status": "ok" if status == 200 else "error", "scenario": scenario}, delay


class _Handler(BaseHTTPRequestHandler):
    def do_GET(self):  # noqa: N802
        parts = self.path.strip("/").split("/")
        r = demo_response(parts[1]) if len(parts) >= 2 and parts[0] == "demo" else None
        if r is None:
            self.send_response(404)
            self.end_headers()
            return
        import time
        time.sleep(r[2])
        body = json.dumps(r[1]).encode()
        try:
            self.send_response(r[0])
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def log_message(self, *a):
        pass


def start_demo_server(port: int = 0):
    srv = ThreadingHTTPServer(("127.0.0.1", port), _Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, f"http://127.0.0.1:{srv.server_address[1]}"

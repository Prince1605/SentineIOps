# Tools

Each tool: unique `name`, `description`, pydantic input schema, strict output schema (unknown fields rejected), validation, handler, structured errors, execution metadata (`duration_ms`, `attempt`, `injected_fault`). Full JSON schemas: `GET /api/tools`.

| Tool | Key inputs | Key outputs | Notes |
|---|---|---|---|
| `log_analyzer` | `path`, `parser` (auto/json/text/generic), `start/end`, `levels` | parser used, parse ratio, level counts, exception groups with category, excerpts, first/last error, security flags | Deterministic; sends excerpts only. `parse_error` (hint `generic`) when <50% parsed |
| `error_pattern_detector` | `path`, `parser`, `window_minutes`, `pivot` | buckets, baseline (median), spikes (>=3x baseline), groups, before/after counts | Spike = bucket >= max(3, 3x max(median,1)) |
| `deployment_inspector` | `path`, `incident_time`, `lookback_hours`, `window_minutes` | recent deployments, nearest before incident, `within_window` | Synthetic JSON records (Git metadata not implemented) |
| `metrics_analyzer` | `path` (CSV), `thresholds` | per-metric stats, sustained anomalies (median/MAD of first third), threshold violations, trend | Defaults: CPU 85, memory 90, p95 latency 1000 ms |
| `api_health_checker` | `url`, `attempts`, `timeout_s`, `mode` (http/tcp) | per-attempt status/latency, classification, timeouts | Allow-listed URLs only; no redirects; all-timeouts → retryable `timeout` |
| `database_health_checker` | `target` (name only), `repeats` | reachable, latency, integrity, pool stats, pool exhausted | Read-only SQLite URI + fixed statements; unreachable DB is a *finding*, not a tool error |

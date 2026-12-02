# Agent design

## Loop
1. **Goal understanding** → `GoalSpec` (service, symptoms, timeframe, sources, outcome, constraints, missing info). Missing essentials → status `needs_input`.
2. **Plan** → tasks with id, description, objective, tool, inputs, dependencies, status, expected evidence, completion criteria. The controller drops unknown tools, duplicates and over-limit tasks, and marks tools outside the permitted data sources as skipped by policy.
3. **Act**: registry validates args (pydantic), applies a timeout, validates the output schema, returns a structured `ToolResult`.
4. **Recover** (if failed/empty): see below.
5. **Evidence**: deterministic extraction; every item has an id, tool, timestamp and source.
6. **Reflect**: the reasoning step may add tasks, adjust the inputs of pending tasks (e.g. set the deployment time as the *pivot* for a before/after error comparison), or skip tasks.
7. **Stop** when: plan exhausted, `max_iterations`, `max_tool_calls`, `max_duration`, 3 steps without new evidence, or evidence is sufficient (a verified hypothesis, >=4 tasks done).
8. **Synthesize → validate → report.**

## Recovery (agent/recovery.py)
| Situation | Strategy |
|---|---|
| Log format unknown (`parse_error`, hint `generic`) | Retry once with the generic parser, validate result |
| Timeout / transient / internal | Retry up to `MAX_RETRIES` with exponential backoff |
| Malformed tool output | Retry once |
| API probe still timing out | Fall back to a TCP reachability check (separates "hung" from "down"); remains recorded as uncertainty |
| Empty result inside a time filter | Retry without the filter, then once more, then give up (never guess) |
| validation / policy / not-found | No retry |
Hard limits are in code (`config.py`); the LLM cannot change them.

## Loop prevention
Fingerprint (`tool + canonical inputs`) rejects duplicate tasks and skips already-successful actions; dependency cycles are skipped; plan-size cap; no-progress stop.

## Evidence rules (anti-hallucination)
- **verified**: >=2 *different tools* support it and no evidence contradicts it.
- **suspected**: some support, not enough to verify. **inconclusive**: contradictory/ambiguous. **unverified**: no valid evidence.
- Any list of hypotheses (including LLM-written) passes `validate_hypotheses`, which drops invented evidence ids and downgrades overclaims.
- Confidence is a label (`low/medium/high`) derived from agreement, explicitly *not* a calibrated probability.
- The "bad deployment" hypothesis requires a before/after error comparison; errors that pre-date the deployment make it *inconclusive* (scenario 7).

## Security
No shell/code execution; paths confined to per-tool subfolders; API probes only to allow-listed URL prefixes (normalized, no redirects); DB checker runs fixed read-only statements on a configured name; secrets redacted and prompt-injection phrases neutralised in anything surfaced from logs; the LLM prompt marks tool output as untrusted data; failure injection is a separate module and can be disabled.

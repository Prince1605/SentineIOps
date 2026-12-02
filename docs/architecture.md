# Architecture

**Phase-0 review of the proposed design.** Kept: FastAPI/Pydantic, custom loop, registry, SQLite, React+Vite+Tailwind, pytest. Changed:
- *Merged* `planner/executor/reflection/state` into fewer modules (`controller`, `recovery`, `analysis`, `evidence`, one LLM adapter per mode). The spec said not to create files for their own sake.
- *Dropped* SQLAlchemy: two tables, stdlib `sqlite3` is enough. *Dropped* Pandas: the stdlib covers the statistics. *Added* nothing beyond the spec (no LangChain, Redis, Docker).
- *Added* a **mock reasoning engine** (rule-based, no ground truth) so the loop is testable and demoable offline; and a deterministic **evidence-rule layer** because LLM confidence cannot be trusted.
- Live updates use **polling of a persisted event log** (simpler and restart-safe than SSE; same real events).

## Components
| Module | Responsibility |
|---|---|
| `api/routes.py` | REST: create/list/get investigations, events (`?after=`), report (json/md), stats, scenarios, tools |
| `services/investigation_service.py` | Builds context, LLM, registry; runs the controller (background thread); persists status/report |
| `agent/controller.py` | The loop: plan → pick task → execute with recovery → evidence → reflect → apply plan changes → stop conditions → synthesize → report |
| `agent/recovery.py` | Deterministic bounded recovery policy |
| `agent/analysis.py` | Hypothesis rules, validation/downgrade, severity |
| `agent/evidence.py` | Observation → traceable evidence items (id, tool, timestamp, source) |
| `agent/mock_llm.py`, `openai_llm.py` | Same interface: `parse_goal`, `plan`, `reflect`, `synthesize` |
| `tools/*` | Six independently testable tools; `registry.py` validates inputs/outputs and enforces timeouts |
| `testing/failure_injection.py` | Fault injection, separate from tool code (registry calls one hook) |
| `demo_endpoints.py` | Simulated "broken service" endpoints the API probe can hit |
| `database/db.py` | SQLite: `investigations`, `events` |

## Data flow and events
Every step appends an event (`tool_call`, `tool_observation`, `recovery`, `reflection`, `plan_created`, …) to SQLite. The UI renders exactly these events, nothing is simulated.

## Database design
`investigations(id, goal, service, scenario, status, request, report, stats, root_cause, severity, error, created_at, finished_at)`; `events(id, investigation_id, ts, type, data)` indexed by `(investigation_id, id)`.

## API cost
Mock mode: free. OpenAI mode: ~4 small JSON chat calls per task + 1 synthesis per investigation (a few thousand tokens total; low cost with a mini model).

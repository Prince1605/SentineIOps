# SentinelOps: Autonomous AI-Powered Production Incident Investigator

An agentic AI system that behaves like a junior SRE: given a high-level incident goal it **plans dynamically, chooses tools, reads the evidence, recovers from failures, and writes an evidence-backed report**, without ever presenting a guess as a fact.

> Take-home for *Agentic AI Engineer Intern*. Everything runs on **synthetic data** (no dataset was provided); see `docs/assumptions.md`.

**How to run / deploy → [HOW_TO_RUN_AND_DEPLOY.md](HOW_TO_RUN_AND_DEPLOY.md)**

## Requirement map (a)–(e)
| Requirement | Where it is demonstrated |
|---|---|
| (a) Accept a high-level goal | `POST /api/investigations`, `MockLLM/OpenAILLM.parse_goal` → `GoalSpec`; asks for missing info (`needs_input`) instead of inventing it |
| (b) Autonomous decomposition | LLM-proposed plan, then **re-planned after every observation** (tasks added/modified/skipped by reflection) |
| (c) ≥2 distinct tools | 6 registry tools: log analyzer, error-pattern detector, deployment inspector, metrics analyzer, API health checker, DB health checker |
| (d) Self-correction | `agent/recovery.py`: parser fallback, bounded retries with backoff, TCP fallback for API timeouts, empty-result widening; limits + duplicate/loop prevention |
| (e) Structured report | JSON + Markdown with plan, evidence, timeline, failures, recoveries, limitations |

## Architecture in one picture
```mermaid
flowchart TD
  U[User goal] --> API[FastAPI] --> SVC[Investigation service]
  SVC --> C[Agent controller]
  C --> P[Planner: LLM or mock]
  C --> R[Tool registry: schema validation, timeout, output validation]
  R --> T[6 deterministic tools]
  T --> O[Observation] --> E[Evidence extraction]
  E --> F[Reflection] --> C
  R -. failure .-> RC[Recovery policy: retry / alternative parser / TCP fallback]
  RC --> R
  C --> S[Synthesis] --> V[Evidence rules: verified needs >= 2 tools, no contradiction]
  V --> RP[Report JSON + Markdown]
  C --> EV[(SQLite event log)] --> UI[React dashboard polling events]
```
The LLM only **proposes**. Code enforces: permitted tools, argument schemas, execution limits, retry policy, and the rule that "verified" requires two independent tools and no contradicting evidence (`agent/analysis.py::validate_hypotheses` downgrades overclaims).

## Quick start
```bash
cd backend && pip install -r requirements.txt && python -m pytest tests -q
python -m uvicorn app.main:app --port 8000      # + cd ../frontend && npm install && npm run dev
```

## Docs
`docs/architecture.md` · `docs/agent-design.md` · `docs/tools.md` · `docs/testing.md` · `docs/assumptions.md` · `docs/benchmark_results.md`

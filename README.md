# SentinelOps: Autonomous AI-Powered Production Incident Investigator

**SentinelOps** is an agentic SRE assistant that investigates production incidents end-to-end. Given a high-level symptom or goal (for example, *"Investigate why `shop-api` started returning HTTP 500 errors after the latest deployment"*), the system **plans its own diagnostic steps, runs inspection tools, recovers from tool failures, cross-checks evidence, and compiles an evidence-backed post-mortem report**—without ever presenting an unverified guess as a confirmed root cause.

> **Note on data & offline mode:** Everything runs out of the box on deterministic synthetic incident fixtures (`sample_data/`) with `LLM_MODE=mock`—no external cloud services or API keys are required to test or evaluate the project. See [`docs/assumptions.md`](docs/assumptions.md).

---

## How It Works

Instead of letting an LLM execute arbitrary actions, SentinelOps pairs a planner/reflector with strict code-enforced guardrails:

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

- **Code enforces safety & honesty:** Tool allow-lists, argument schemas, iteration/call budgets, retry policies, and verification rules (`verified` requires corroboration from at least two independent tools and zero contradicting evidence in `agent/analysis.py::validate_hypotheses`) are all enforced deterministically in Python.
- **Asks instead of guessing:** If a custom goal lacks required context (such as which service or data sources to check), the agent pauses in `needs_input` and asks clarifying questions rather than fabricating parameters.

---

## Requirement Map (a)–(e)

| Requirement | Where it is demonstrated |
|---|---|
| **(a) Accept a high-level goal** | `POST /api/investigations`, `MockLLM/OpenAILLM.parse_goal` → `GoalSpec`; requests missing info (`needs_input`) instead of inventing it |
| **(b) Autonomous decomposition** | LLM-proposed plan, dynamically **re-planned after every observation** (tasks added, modified, or skipped during reflection) |
| **(c) ≥ 2 distinct tools** | 6 registry tools: `log_analyzer`, `error_pattern_detector`, `deployment_inspector`, `metrics_analyzer`, `api_health_checker`, `database_health_checker` |
| **(d) Self-correction** | `agent/recovery.py`: parser fallback, bounded retries with exponential backoff, TCP fallback for API timeouts, empty-result widening, loop prevention |
| **(e) Structured report** | JSON + Markdown post-mortem with executive summary, error timeline chart, ranked hypotheses, evidence catalog, recoveries, and limitations |

---

## Quick Start & How to Use It

**Prerequisites:** Python 3.12+ and Node.js 20+.

### 1. Run Locally (Development — Two Terminals)

**Terminal 1 — Backend (port `8000`):**
```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate  |  macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env               # Windows: copy .env.example .env
python -m uvicorn app.main:app --reload --port 8000
```

**Terminal 2 — Frontend (port `5173`, proxies `/api` to backend):**
```bash
cd frontend
npm install
npm run dev
```

Open **http://localhost:5173** in your browser. *(For single-process production mode or cloud deployment instructions, see [`HOW_TO_RUN_AND_DEPLOY.md`](HOW_TO_RUN_AND_DEPLOY.md).)*

### 2. Using the Web Interface

1. **Overview Dashboard (`/`):** View KPI summaries (completed runs, verified root causes, total tool calls, recovery attempts), filter/search past investigations, and jump straight to recent findings.
2. **Start an Investigation (`/new`):**
   - Pick any **synthetic incident scenario** on the left (e.g., *HTTP 500 after deployment*, *Database connection exhaustion*, *Unfamiliar log format*) **or** write a custom goal.
   - Toggle which **data sources** the agent is allowed to inspect (`logs`, `deployments`, `metrics`, `api`, `database`) and adjust iteration/tool-call guardrails.
   - *(Optional)* Select a **Simulated fault injection** (e.g., *Log analyzer times out once* or *API probe times out*) to watch the recovery engine adapt in real time.
3. **Watch Live Execution (`/i/<id>`):**
   - **Agent execution tab:** Watch the dynamic plan progress bar and live event timeline stream in (plan creation, tool calls, raw observations, reflections, and automatic recoveries).
   - **Findings tab:** Review ranked hypotheses (`Verified`, `Suspected`, `Inconclusive`, `Unverified`), severity assessment, and supporting vs. contradicting evidence.
   - **Final report tab:** Inspect the error-frequency chart, correlated incident timeline, recovery log, recommendations, and export the full report as **JSON** or **Markdown**.

### 3. Optional: Enable a Real LLM (OpenAI)

By default, `LLM_MODE=mock` runs offline at zero cost. To use OpenAI instead, update `backend/.env`:
```env
LLM_MODE=openai
OPENAI_API_KEY=sk-...
OPENAI_MODEL=gpt-4o-mini
```
Restart the backend. Guardrails, tool schemas, and evidence verification rules remain enforced by code, and any API failure automatically falls back to the deterministic engine (logged as an `llm_error` event).

---

## Tests & Benchmarks

Run the test suite and deterministic scenario benchmark from `backend/`:
```bash
cd backend
python -m pytest tests -q
python benchmark.py
```

---

## Repository Structure

```text
SentinelOps/
├── backend/                  # FastAPI app, agent controller, 6 tools, recovery engine, SQLite DB, pytest suite
├── frontend/                 # React + Vite + Tailwind CSS dashboard UI
├── sample_data/              # Deterministic synthetic logs, metrics, deployments, DBs, and ground truth
├── docs/                     # Architecture, agent design, tools, testing, assumptions, benchmark results
├── HOW_TO_RUN_AND_DEPLOY.md  # Local production build & free hosting deployment guide
└── README.md
```

**Documentation:**
[`docs/architecture.md`](docs/architecture.md) · [`docs/agent-design.md`](docs/agent-design.md) · [`docs/tools.md`](docs/tools.md) · [`docs/testing.md`](docs/testing.md) · [`docs/assumptions.md`](docs/assumptions.md) · [`docs/benchmark_results.md`](docs/benchmark_results.md)

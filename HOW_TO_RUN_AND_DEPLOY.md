# SentinelOps: How to Run and Deploy

Prerequisites: **Python 3.12+**, **Node.js 20+** (only to build/run the UI). No API key is needed: the default `LLM_MODE=mock` runs fully offline.

## 1. Run locally (development, two terminals)

```bash
# Terminal 1: backend (port 8000)
cd SentinelOps/backend
python -m venv .venv
source .venv/bin/activate            # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env                 # Windows: copy .env.example .env
python -m uvicorn app.main:app --reload --port 8000
```

```bash
# Terminal 2: frontend (port 5173, proxies /api to the backend)
cd SentinelOps/frontend
npm install
npm run dev
```

Open **http://localhost:5173**, then: *New investigation* → pick a scenario (e.g. "HTTP 500 after deployment") → *Start investigation* → watch the plan, tool calls, retries and reflections stream in on the *Agent execution* tab; read *Findings* and *Final report* (export JSON/Markdown).

Try the self-correction demos: in *New investigation*, set **Simulated failure** to e.g. "Log analyzer times out once", or pick the **Unfamiliar log format** scenario (parser fails, agent switches to the generic parser).
API docs (OpenAPI): http://localhost:8000/docs

## 2. Run as a single process (production-style)

```bash
cd SentinelOps/frontend && npm install && npm run build      # creates frontend/dist
cd ../backend && pip install -r requirements.txt
python -m uvicorn app.main:app --host 0.0.0.0 --port 8000
```
FastAPI serves the built UI and the API from one port: open http://localhost:8000.

## 3. Tests and benchmark

```bash
cd SentinelOps/backend
python -m pytest tests -q            # 58 tests: tools, recovery, agent loop with fake tools, all 8 scenarios, HTTP API
python benchmark.py                  # synthetic benchmark -> docs/benchmark_results.md / .json
python ../sample_data/generate_fixtures.py   # regenerate the synthetic scenarios (deterministic)
```

## 4. Using a real LLM (OpenAI)

Edit `backend/.env`:
```
LLM_MODE=openai
OPENAI_API_KEY=sk-...
OPENAI_MODEL=gpt-4o-mini
```
Restart the backend. The LLM then does goal parsing, planning, reflection and root-cause synthesis. Tool arguments, permissions, limits and the evidence rules for "verified" are still enforced by code, and any LLM failure falls back to the deterministic engine (visible as an `llm_error` event).
**Honesty note:** the OpenAI path is unit-tested against a fake client only; it has not been run against the live API in this repo. Expect to tune prompts. You can also pick the mode per request (`"llm_mode": "openai"`).

## 5. Deploy (single web service, e.g. Render)

1. Push the repo to GitHub.
2. Create a **Web Service** from the repo (Python runtime):
   - **Build command:** `pip install -r backend/requirements.txt && cd frontend && npm ci && npm run build`
     (if `npm ci` complains about a missing lockfile, commit `frontend/package-lock.json` by running `npm install` once locally, or use `npm install`)
   - **Start command:** `cd backend && python -m uvicorn app.main:app --host 0.0.0.0 --port $PORT`
3. Environment variables:
   | Variable | Value |
   |---|---|
   | `LLM_MODE` | `mock` (or `openai`) |
   | `OPENAI_API_KEY` | only if `openai`; set as a secret |
   | `DEMO_BASE_URL` | `http://127.0.0.1:<PORT>`, must match the port the service listens on (Render's default is `10000`) |
   | `DB_PATH` | e.g. `/var/data/sentinelops.db` if you attach a persistent disk |
   | `ALLOW_FAILURE_INJECTION` | `true` for demos, `false` for anything public |
   | `CORS_ORIGINS` | only needed if the UI is hosted on a different origin |
4. Open the service URL. Check `/api/health`.

**Notes**
- SQLite lives on local disk. On free tiers the disk is ephemeral, so history resets on redeploy; attach a persistent disk or accept this for a demo.
- `DEMO_BASE_URL` matters because the API Health Checker probes built-in demo endpoints (`/demo/<scenario>/health`) over HTTP; it is deliberately restricted to that allow-list (`ALLOWED` prefix derived from this URL).
- The API has **no authentication**. Do not expose it publicly with real data sources; put it behind a login/reverse proxy first.

### Any Linux VPS (alternative)
```bash
git clone <repo> && cd SentinelOps
python3 -m venv .venv && . .venv/bin/activate && pip install -r backend/requirements.txt
(cd frontend && npm ci && npm run build)
cd backend && cp .env.example .env     # edit values, set DEMO_BASE_URL=http://127.0.0.1:8000
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000   # run under systemd/supervisor, put nginx/Caddy in front for HTTPS
```
These deployment steps were written from the project's structure; I verified the single-process run locally but did not deploy to a hosting provider.

## 6. Troubleshooting
| Symptom | Fix |
|---|---|
| UI shows "Cannot reach the backend" | Start the backend on port 8000 (dev) or check the service URL |
| API probe task fails with `policy_violation` | `DEMO_BASE_URL` doesn't match the port uvicorn is on |
| `llm_mode openai` returns 400 | `OPENAI_API_KEY` not set |
| `ModuleNotFoundError: app` | Run uvicorn/pytest from the `backend/` folder |

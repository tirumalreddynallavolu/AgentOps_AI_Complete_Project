# AgentOps AI
Multi-agent workflow orchestration & evaluation platform.

A working portfolio-grade, local-development application that coordinates planner, executor, synthesizer and evaluator roles in a LangGraph workflow. Human approval pauses execution at a durable database checkpoint. A real Model Context Protocol (MCP) server exposes three read-only fictional business tools, which can run concurrently. React displays the run, plan, audit events, report and quality scores.

**Start in demo mode:** no API key, Redis or PostgreSQL required. **Live mode:** enables OpenAI structured-output planning, synthesis and LLM-as-judge evaluation. Tools remain synthetic in either mode. This is not a hosted or production-hardened enterprise service.

## 1. Quickest setup — Docker Desktop

Requirements: Docker Desktop with Compose v2. On Windows, ensure Docker Desktop is running.

Open PowerShell inside the extracted `agentops-ai` folder:

```powershell
Copy-Item .env.example .env
docker compose up --build
```

On macOS/Linux use `cp .env.example .env` in place of Copy-Item.
Open **http://localhost:8080** for the dashboard. Swagger API docs: **http://localhost:8000/docs**.

Compose provides React/Nginx, FastAPI, PostgreSQL and Redis. The API and frontend ports are bound to loopback, not the public network. PostgreSQL data persists in a Docker volume.

Stop services with `docker compose down`. To intentionally delete the database and all workflow data, use `docker compose down -v` instead.

## 2. Run directly on Windows without Docker

Install Python 3.12 and Node.js 22 LTS (with npm). Both terminals must start in the extracted project root.

**Terminal 1 — backend:**

```powershell
cd backend
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
Copy-Item ..\.env.example .env
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

**Terminal 2 — frontend:**

```powershell
cd frontend
npm ci
npm run dev
```

Open **http://localhost:5173**. Direct development uses an automatically created SQLite database (`backend/agentops.db`), no Redis by default, and the actual local MCP subprocess. To use a different port, update the Vite proxy and CORS origins accordingly.

macOS/Linux equivalents:

```bash
cd backend
python3.12 -m venv .venv
. .venv/bin/activate
pip install -r requirements-dev.txt
cp ../.env.example .env
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
# second terminal: cd frontend && npm ci && npm run dev
```

## 3. First end-to-end demo

1. Choose **Support operations** in the dashboard.
2. Keep **Demo** and **Require human approval** enabled; start the workflow.
3. Review the dynamically selected plan. Approve it to start tool execution (or reject it).
4. Watch the execution trace. The planner launches three independent MCP calls concurrently, and the synthesis agent builds a report.
5. Open **Plan & tools** for the raw evidence and **Report** for source-tagged findings.
6. Open **Evaluation** for the 0–100 rubric. Demo values are deterministic checks; they are not LLM judgments.
7. Run another workflow in the same workspace and mode to see the recalled memory count. Open **Agent memory** to inspect stored summaries.

The three example tools use fictional evidence: knowledge base search, operations statistics and savings estimation. No tool performs financial transactions, sends emails, or modifies external systems.

## 4. Enable OpenAI live mode

Create an API key in your own OpenAI developer account. API usage is billed separately from a ChatGPT subscription. Keep the key server-side.

For Docker edit the root `.env`; for direct development edit `backend/.env`:

```dotenv
DEMO_MODE=false
OPENAI_API_KEY=YOUR_OWN_KEY
OPENAI_MODEL=gpt-4.1-mini
OPENAI_JUDGE_MODEL=gpt-4.1-mini
```

Restart the backend (or run `docker compose up -d --build` again). Confirm **System status** shows live mode enabled. In the workflow modal choose **Live**. The implementation uses OpenAI Responses structured outputs into Pydantic schemas. Use a model available to your account that supports structured outputs; you can configure separate planning and judging models. Live requests transmit the goal, synthetic tool outputs and recalled workspace context to OpenAI. Avoid confidential data. No OpenAI key is bundled.

## 5. Architecture

```mermaid
flowchart LR
  UI[React dashboard] -->|REST| API[FastAPI]
  API -->|WebSocket events| UI
  API --> DB[(PostgreSQL or SQLite)]
  API --> G[LangGraph]
  G --> P[Planner agent]
  P --> A{Approval required?}
  A -->|Yes| H[Durable approval checkpoint]
  H -->|Approved| E[Parallel executor]
  H -->|Rejected| END1[Stop]
  A -->|No| E
  E --> M[MCP stdio server]
  M --> T1[Knowledge search]
  M --> T2[Operations metrics]
  M --> T3[Savings estimate]
  E --> R[(Optional Redis cache)]
  E --> S[Synthesis agent]
  S --> J[Evaluator agent]
  J -->|Below 80, first attempt| S
  J -->|Finish| F[Complete or needs review]
  F --> DB
```

The same graph is used in both modes. The approval branch terminates one graph invocation after saving the plan and memory in the database. Approval starts a new invocation at the executor using that saved checkpoint (not LangGraph native durable interrupt/checkpointer). Independent tool calls use asyncio.gather over an actual initialized MCP ClientSession. An allowlist and advertised tool discovery enforce the available schema. Each tool has a timeout, three attempts with backoff, and visible failure events. Report synthesis is revised once after a low evaluation; unresolved failures move the run to needs_review. PostgreSQL/SQLite stores run snapshots, traces and workspace-scoped memory. Redis provides optional TTL tool-result caching. WebSockets stream ordered durable DB events with cursor recovery.

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for node behavior, API reference, data model and design tradeoffs.

## 6. Test and evaluate

After installing backend development dependencies, from `backend/`:

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

macOS/Linux: `python -m pytest -q` with the virtual environment active.
Tests exercise the real MCP protocol, concurrent tool workflow, approvals, duplicate approval protection, restart persistence, memory recall, WebSocket delivery, input validation, retry, and evaluation revision routing.

Build the frontend from `frontend/`:

```bash
npm ci
npm run build
```

Optional browser smoke test, with both services running: `npx playwright install chromium` then `npm run test:e2e` from `frontend/`. Set `AGENTOPS_UI_URL` if testing a different frontend URL. This creates a new demo run in a unique workspace.

Run the 5-case benchmark while the backend is running (from `backend/`):

```bash
python scripts/evaluate.py --mode demo
# Optional, API charges apply and live mode must be enabled:
python scripts/evaluate.py --mode live
```

This writes `evaluation-results.json`: per-case selected tools, pass/fail, rubric/model score and duration. It uses synthetic fixtures and does not prove real-world model accuracy. Record actual results rather than inventing metrics.

## 7. Project map

```text
agentops-ai/
  README.md
  .env.example
  compose.yaml
  .github/workflows/ci.yml
  backend/
    app/
      main.py          # API, lifespan, task dispatch and WebSocket streaming
      engine.py        # actual LangGraph state machine and conditional edges
      intelligence.py  # demo logic and OpenAI structured output agents
      mcp_server.py    # local MCP protocol server and synthetic tools
      tools.py         # MCP client, concurrent calls, retry, cache
      store.py         # SQLite/PostgreSQL persistence
      models.py        # validated inputs and outputs
      config.py
    tests/
    scripts/evaluate.py
  frontend/
    src/main.jsx      # React dashboard
    src/styles.css
    vite.config.js
    nginx.conf
  docs/
    ARCHITECTURE.md
    LEARNING_GUIDE.md
    VALIDATION.md
```

## 8. Common troubleshooting

- **No API connection:** ensure the backend terminal is running and check http://localhost:8000/api/health.
- **Port 8000 in use:** stop the other process or update the backend port and frontend proxy.
- **Python module missing:** install requirements in the exact Python environment used to run Uvicorn. Run from `backend/` so the MCP subprocess imports `app.mcp_server`.
- **Live unavailable:** set `DEMO_MODE=false`, supply a valid key, restart. If a model is unavailable, choose one your account can access that supports structured outputs.
- **Database interrupted runs after restart:** use Retry in the dashboard. Pending approvals remain persisted and can be approved after restart.
- **Redis disconnected:** workflows still run, using MCP without result caching. Redis is optional in direct mode.

## 9. Known limits and production next steps

Local prototype, single API worker. No authentication, authorization, tenant isolation, rate limiting, durable job queue, user identities for approvals, secret manager, distributed tracing collector, database migrations, or production load test. The workspace is a grouping key, not a security boundary. Do not expose the service publicly or store sensitive data. Interrupted active runs are marked interrupted on startup and require manual retry; no claim of exactly-once execution. Tool data is fictional even in live mode. Synthetic quality scores cannot establish factual correctness or business impact.

A production deployment would require authenticated users, workspace RBAC, encrypted storage, managed queues/checkpointing, idempotent side-effect tools, stronger observability and prompt-injection tests, policy-based approval gates, and independently labeled evaluation datasets.

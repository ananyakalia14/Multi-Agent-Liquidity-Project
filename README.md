# LiquidityOS

Agentic AI-powered Banking Treasury Intelligence & Liquidity Management Platform.

> **Current Status: Phases 1–8 Complete (Code-Based Multi-Agent Platform Live-Verified)**
> - **Milestone 1 live AgentiQX WF1 gate**: **Passed** (`EXEC-6D00241F3A51`, preserved)
> - **Phase 2 upgraded AgentiQX custom components**: Ready locally in `agentiqx_components/` *(not deployed to live AgentiQX canvases)*
> - **Phase 3–5 financial engines**: 16-table PostgreSQL schema, 90-day synthetic banking data (`seed=42`, 8 scenarios), deterministic WF1 reconciliation, WF2 ETS/ARIMA/XGBoost + Isolation Forest + stress classifier, WF3 SciPy MILP + greedy baseline + collateral haircuts + WF2→WF3 bridge, WF4 HS256 JWT/RBAC/SoD governance & simulation-only execution
> - **Phase 6 & 8 frontend**: Next.js 15 App Router + React 19 + TypeScript strict + Tailwind + Recharts (`13/13` static routes built cleanly) including admin `/settings/llm` and live agent panels across `/liquidity`, `/stress`, `/funding`, `/treasury`, and `/workflows`
> - **Phase 7B code-based agents**: Shared `OllamaProvider`, `BaseAgent`, `ToolRegistry`, `AgentRegistry`, PostgreSQL tracing (`0003`), all four specialised agents (`WF1`–`WF4`), central `AgentOrchestrator` (`0004`), and live Cloudflare Tunnel verification with `llama3.1:8b` (`ORCH-95D632EE48CF`, `ORCH-C9CAA59DF46B`)
> - **External blockers**: AgentiQX cloud **WF3** HTML WAF `HTTP 403` (`EXEC-C40C0DBEDBF4`, `EXEC-E4B5DBAED1A7`) and Chrome remote-debugging unavailable for automated UI screenshots

---

## Repository Layout

```text
intern2/
├── backend/                        # FastAPI backend, SQLAlchemy/Alembic (0001–0004), ML, MILP, Agents & tests
│   ├── app/
│   │   ├── agents/                 # BaseAgent, AgentRegistry, AgentOrchestrator, OllamaProvider, tracing
│   │   │   ├── definitions/        # liquidity_agent, stress_agent, funding_agent, treasury_agent
│   │   │   ├── llm/                # ollama_provider.py (SSRF allow-list + Fernet encryption)
│   │   │   ├── schemas/            # AgentRequest, AgentContext, AgentResult
│   │   │   ├── tools/              # Isolated ToolRegistry + WF1–WF4 tool modules
│   │   │   └── tracing/            # TraceService + agent_traces/agent_trace_events models
│   │   ├── api/v1/                 # REST routers (data, recon, ML, funding, governance, agents, orchestrator, LLM)
│   │   ├── core/                   # config, jwt_auth (stdlib HS256)
│   │   ├── db/                     # SQLAlchemy models (16 core + 3 agent/orchestration tables)
│   │   ├── integrations/agentiqx/  # Optional AgentiQX client (langflow_run + envelope modes)
│   │   ├── ml_engine/              # ETS, ARIMA, XGBoost, Isolation Forest, stress classifier
│   │   ├── optimisation/           # SciPy MILP solver, greedy baseline, WF2->WF3 bridge
│   │   ├── scripts/                # seed_synthetic_data.py
│   │   └── services/               # reconciliation_engine.py, orchestrator.py
│   ├── alembic/versions/           # 0001 -> 0002 -> 0003 -> 0004 (all additive & reversible)
│   └── tests/                      # 46 non-integration tests + 8 live integration tests
├── frontend/                       # Next.js 15 App Router + React 19 + TS strict + Tailwind + Recharts
│   └── src/app/                    # /login, /dashboard, /liquidity, /stress, /funding, /treasury, /workflows, /audit, /settings/llm
├── agentiqx_components/            # Upgraded AgentiQX custom components + agent_definitions.json
├── LiquidityOS_AgentiQX_Baselines/ # Unmodified original reference baseline scripts
├── docker-compose.yml              # Local PostgreSQL 16 (+ optional Redis 7)
├── .env.example                    # Environment configuration template (no secrets)
└── .gitignore
```

---

## Quick Start (Local Development)

### 1. Configure Environment
```powershell
Copy-Item .env.example .env
```
Edit `.env` locally (gitignored — never commit real keys):
- `POSTGRES_PORT` / `DATABASE_URL` (local dev maps Docker Postgres to **`5433`** if host `5432` is already occupied)
- `JWT_SECRET_KEY` and `SERVICE_API_KEY`
- `LLM_SETTINGS_ENCRYPTION_KEY` (optional Fernet key for encrypting Cloudflare Access secrets at rest)
- `LLM_ALLOWED_HOSTS` (SSRF allow-list, e.g. `localhost,127.0.0.1,.trycloudflare.com`)
- Optional AgentiQX settings: `AGENTIQX_BASE_URL`, `AGENTIQX_API_KEY`, `AGENTIQX_AUTH_HEADER=x-api-key`, `AGENTIQX_REQUEST_FORMAT=langflow_run`, `AGENTIQX_*_FLOW_ID`

### 2. Start PostgreSQL
```powershell
docker compose up -d postgres
```

### 3. Install Backend Dependencies, Migrate & Seed Synthetic Data
```powershell
cd backend
uv venv
.\.venv\Scripts\Activate.ps1
uv pip install -e ".[dev]"
alembic upgrade head       # Migrates to 0004_phase7b7_orch_runs (head)
python -m app.scripts.seed_synthetic_data
```

### 4. Run Backend (FastAPI) & Frontend (Next.js)
```powershell
# Terminal 1 — FastAPI (http://localhost:8000/docs)
cd backend
uvicorn app.main:app --reload --port 8000

# Terminal 2 — Next.js (http://localhost:3000)
cd frontend
npm install
npm run dev
```

### 5. Configure Ollama via Cloudflare Tunnel (Admin UI)
1. Log in as role `admin` at `/login` (dev token endpoint disabled when `APP_ENV=production`).
2. Open `/settings/llm` — all requests pass through FastAPI (never direct browser-to-Ollama).
3. Enter your Ollama base URL (e.g. `http://localhost:11434` or your `https://<id>.trycloudflare.com` tunnel URL), optional Cloudflare Access credentials, select a tool-calling-capable model such as **`llama3.1:8b`** *(recommended over `qwen2.5-coder:7b`, which returned tool JSON as plain text in live tests)*.
4. Run **Test Connection**, **Discover Models**, **Test Prompt**, and **Test Tool Calling**.
5. Settings are persisted to gitignored `backend/.runtime_llm_settings.json` with Fernet-encrypted secrets.

---

## Database Schema & Migrations

Alembic head: **`0004_phase7b7_orch_runs`** (`20` tables total including `alembic_version`).

| Revision | Tables Added | Rollback |
|---|---|---|
| `0001_m1_exec_tables` | `analysis_runs`, `workflow_executions` (initial) | Reversible |
| `0002_phase3_full_16_tables` | Full 16-table schema: `entities`, `bank_accounts`, `financial_transactions`, `liquidity_positions`, `analysis_runs`, `workflow_executions`, `model_versions`, `forecast_results`, `anomaly_records`, `stress_assessments`, `funding_sources`, `collateral_records`, `funding_strategies`, `approval_requests`, `treasury_actions`, `audit_logs` | Reversible |
| `0003_phase7b2_agent_traces` | `agent_traces`, `agent_trace_events` (ordered lifecycle events, secret redaction) | `alembic downgrade 0002_phase3_full_16_tables` |
| `0004_phase7b7_orch_runs` | `orchestration_runs` (deterministic state machine, idempotency, stage payloads, trace IDs) | `alembic downgrade 0003_phase7b2_agent_traces` |

All synthetic records carry `is_synthetic=true` (seed `42`, 90 days `2026-09-28`–`2026-12-26`, 8 documented scenarios: `normal_liquidity`, `withdrawal_spike`, `delayed_inflows`, `increased_settlement_obligations`, `funding_source_unavailable`, `insufficient_funding`, `approval_rejected`, `approval_granted`).

---

## Key API Endpoints

| Domain | Endpoints |
|---|---|
| Health & Optional AgentiQX | `GET /api/v1/health`, `GET /api/v1/health/agentiqx`, `/api/v1/analyses`, `/api/v1/workflows/*`, `/api/v1/webhooks/*`, `/api/v1/agent-tools/*` |
| Financial Data (Phase 3) | `/api/v1/entities`, `/api/v1/entities/{id}/{accounts,transactions,liquidity-positions,funding-sources,collateral}`, `/api/v1/forecasts`, `/api/v1/stress-assessments`, `/api/v1/funding-strategies`, `/api/v1/approvals`, `/api/v1/treasury-actions` |
| WF1 Reconciliation | `POST /api/v1/reconciliation/run`, `GET /api/v1/reconciliation/{run_id}`, `.../report`, `.../exceptions` |
| WF2 ML & Stress | `POST /api/v1/ml/forecast`, `GET /api/v1/ml/metrics`, `POST /api/v1/ml/anomalies`, `POST /api/v1/ml/stress-assessment` |
| WF3 Funding Optimisation | `POST /api/v1/funding/optimise`, `POST /api/v1/funding/compare`, `GET /api/v1/funding/strategies/{id}`, `.../alternatives` |
| WF4 Governance & Simulation | `POST /api/v1/auth/token` *(dev only)*, `GET /api/v1/approvals/{id}`, `POST /api/v1/approvals/{id}/decision`, `POST /api/v1/treasury/actions/simulate`, `GET /api/v1/audit-logs` |
| LLM Admin Settings | `GET /api/v1/settings/llm/health`, `GET/PUT /api/v1/settings/llm`, `POST .../test`, `GET .../models`, `POST .../test-prompt`, `POST .../test-tool` |
| Agents & Tracing | `POST /api/v1/agents/{liquidity,stress,funding,treasury}/run`, `GET /api/v1/agents/traces`, `GET /api/v1/agents/traces/{trace_id}` |
| Central Orchestrator | `POST /api/v1/orchestrator/analyze`, `GET /api/v1/orchestrator/runs`, `GET /api/v1/orchestrator/runs/{run_id}` |

---

## Roles, RBAC & Safety Invariants

- **Roles**: `treasury_analyst`, `treasury_approver`, `auditor`, `admin` (HS256 JWT; identity always derived from backend token claims, never LLM output).
- **Separation of Duties**: A requester (`requested_by`) receives `HTTP 403` if attempting to decide their own approval.
- **No LLM Approvals**: `treasury_coordination_agent` has **no** approve or reject tool; human decisions require `POST /api/v1/approvals/{approval_id}/decision` by `treasury_approver` or `admin`.
- **Auditor Read-Only**: Auditors cannot run reconciliation, forecasts, optimisation, proposal creation, simulation, or orchestrator modes other than `analyse_only`.
- **Simulation-Only Lock**: `ENABLE_LIVE_BANKING_EXECUTION` is hard-locked to `false` (startup fails if enabled). All `treasury_actions` and `orchestration_runs` enforce `simulation_only=true` and `live_execution_permitted=false`.
- **Server-Side Tool Gates**: Execution tools (`run_liquidity_reconciliation`, `run_liquidity_forecast`, `run_liquidity_anomaly_detection`, `optimise_funding_strategy`, `prepare_treasury_action`, `simulate_approved_action`) default to disabled unless explicitly enabled per request.

---

## Automated Testing & Verification

```powershell
# Backend (non-integration suite: 46 passed, 8 deselected)
cd backend
.\.venv\Scripts\pytest.exe -m "not integration" -v

# Live AgentiQX integration tests (WF1 preserved; WF3 blocked by external WAF 403)
.\.venv\Scripts\pytest.exe tests/test_live_agentiqx_wf1.py -m integration -v

# Frontend TypeScript & production build (13/13 static routes)
cd ..\frontend
npm run typecheck
npm run build
```

---

## Known Limitations & External Blockers

1. **AgentiQX WF3 WAF blocker**: Cloud WF3 calls returned an upstream HTML WAF `HTTP 403` page (`EXEC-C40C0DBEDBF4`, `EXEC-E4B5DBAED1A7`). Code-based FastAPI + Ollama WF3 is the authoritative path; do not repeatedly probe the blocked AgentiQX endpoint.
2. **Saved AgentiQX canvases**: Live AgentiQX canvases still host original prototype scripts, not the upgraded `agentiqx_components/` copies.
3. **Synthetic data horizon**: 90 days of deterministic synthetic history (`is_synthetic=true`) supports prototype benchmarking only — not production banking calibration.
4. **`BaseAgent` timeout vs Ollama timeout**: `BaseAgent.timeout_seconds` defaults to `60.0s` while `/settings/llm` may configure up to `120.0s`–`300.0s`; heavy local LLM turns near `60s` may time out on default `BaseAgent` calls.
5. **Browser screenshot verification**: Automated Chrome DevTools screenshots require `chrome://inspect/#remote-debugging` to be enabled; HTTP smoke checks previously verified `HTTP 200` on frontend/backend routes.
6. **Read-endpoint auth hardening**: `GET /api/v1/approvals/{id}`, `GET /api/v1/audit-logs`, and `GET /api/v1/orchestrator/runs*` remain unauthenticated in local dev mode for Phase 5/6 compatibility; require JWT auth on all read endpoints prior to any shared/production deployment.

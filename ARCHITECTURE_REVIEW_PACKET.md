# LiquidityOS / MoneyFlow — Architecture Review Packet

> **Scope & Method:** This read-only architecture inventory was compiled directly from source code inspection, live container/database checks, and executed tests in `d:\Liquidity_OS\intern2\intern2` on **2026-12-28**. No secrets, tokens, passwords, or `.env` values are included.
>
> **Status Legend:**
> - **Implemented** — Present in active source code.
> - **Tested / Live-Verified** — Verified by automated tests and/or live runtime execution in this environment.
> - **Partially Implemented** — Present with known gaps or prototype-only caveats.
> - **Planned / Not Present** — Not implemented in the inspected codebase.

---

## 1. Application Overview

| Attribute | Actual Finding |
|---|---|
| **Product Name** | **MoneyFlow** (rebranded UI & `APP_NAME`; originally **LiquidityOS** — internal package, database, container, and AgentiQX baseline names still use `liquidityos`) |
| **Application Purpose** | Agentic AI-powered Banking Treasury Intelligence & Liquidity Management prototype covering cash reconciliation (WF1), ML liquidity forecasting/anomaly/stress assessment (WF2), constrained MILP funding optimisation (WF3), and RBAC/SoD human-approved simulation-only treasury governance (WF4). |
| **Frontend Stack** | Next.js 15 (App Router), React 19, TypeScript (strict), Tailwind CSS, `framer-motion`, `lucide-react`, Recharts, `Nunito` Google Font |
| **Backend Stack** | Python 3.12 (Docker `python:3.12-slim`), FastAPI, SQLAlchemy 2, Alembic, Pydantic v2 / `pydantic-settings`, HTTPX, `psycopg[binary]`, `cryptography` (Fernet), `langchain-ollama` |
| **ML & Optimisation Stack** | NumPy, Pandas, SciPy (MILP), scikit-learn, `statsmodels` (ETS/ARIMA), XGBoost |
| **Database** | PostgreSQL 16 (`postgres:16-alpine`), 20 tables including `alembic_version` |
| **Local LLM** | Ollama (`llama3.2:3b` active default; `qwen3.5:4b` and `qwen3:4b` also detected on host) |
| **Current Deployment** | **Local hybrid setup** — PostgreSQL and FastAPI run in Docker Compose (`liquidityos-postgres` on host port `5433`, `liquidityos-backend` on host port `8000`); Next.js dev server runs on host port `3000`; Ollama runs on host port `11434` (reached from backend container via `http://host.docker.internal:11434`). |
| **Render / Cloud Deployment** | **Not configured in repo** — No `render.yaml`, `vercel.json`, or `Procfile` files exist in the workspace. |

### Service Communication Map
- **Browser (`localhost:3000`) → Next.js Frontend (`localhost:3000`)**: Serves React/App Router UI and static assets (`/logo.png`, `/logo-mark.png`, `/logo-wordmark.png`).
- **Browser → FastAPI Backend (`http://localhost:8000/api/v1`)**: Direct REST calls via `fetch()` with optional `Authorization: Bearer <JWT>` header (CORS allows `http://localhost:3000` and `http://127.0.0.1:3000`).
- **FastAPI Backend → PostgreSQL (`postgres:5432` internal / `localhost:5433` host)**: SQLAlchemy ORM + Alembic migrations via `postgresql+psycopg://...`.
- **FastAPI Backend → Ollama (`http://host.docker.internal:11434`)**: Via `OllamaProvider` + `langchain_ollama.ChatOllama`, gated by `LLM_ALLOWED_HOSTS` SSRF allow-list.
- **FastAPI Backend → AgentiQX Cloud (`https://app.agentiqx.io/api/v1/run/{flow_id}?stream=false`)**: **Optional** explicit invocation only via `POST /api/v1/workflows/{workflow_key}/execute`. Not used during default `ORCHESTRATION_MODE=backend` agent runs.
- **AgentiQX → FastAPI Backend**: Callback/tool routes exist (`/api/v1/agent-tools/*` guarded by `X-Service-API-Key` / Bearer, and `/api/v1/webhooks/agentiqx/{workflow_key}` with HMAC-SHA256 verification).

---

## 2. Frontend Architecture

### Actual Pages & Routes (`frontend/src/app/`)

| Route | File | Access Gate | Purpose |
|---|---|---|---|
| `/` | `app/page.tsx` | Client redirect | Redirects authenticated users to `/dashboard`, unauthenticated users to `/login`. |
| `/login` | `app/login/page.tsx` | Public (redirects to `/dashboard` if signed in) | Animated **Sign In / Sign Up** page; issues real HS256 JWT via `POST /api/v1/auth/token`. |
| `/dashboard` | `app/dashboard/page.tsx` | `AppShell` auth gate | Executive KPI overview, 30-day closing balance area chart, risk pie chart, inflows/outflows bar chart, recent funding strategies & workflow activity. |
| `/liquidity` | `app/liquidity/page.tsx` | `AppShell` auth gate | Accounts, transactions, WF1 reconciliation trigger, and embedded `AgentExecutionPanel` for WF1. |
| `/stress` | `app/stress/page.tsx` | `AppShell` auth gate | ML forecasts, model metrics, anomaly detection, stress assessments, and embedded `AgentExecutionPanel` for WF2. |
| `/funding` | `app/funding/page.tsx` | `AppShell` auth gate | Funding sources, collateral positions, MILP vs. greedy comparison/optimisation, and embedded `AgentExecutionPanel` for WF3. |
| `/treasury` | `app/treasury/page.tsx` | `AppShell` auth gate | Approval requests, approve/reject controls, simulation-only execution, and embedded `AgentExecutionPanel` for WF4. |
| `/workflows` | `app/workflows/page.tsx` | `AppShell` auth gate | AgentiQX health check, workflow execution history, orchestration run launcher & history. |
| `/audit` | `app/audit/page.tsx` | `AppShell` auth gate | Read-only audit log viewer (`GET /api/v1/audit-logs`). |
| `/settings/llm` | `app/settings/llm/page.tsx` | `AppShell` auth gate (sidebar link shown only to `admin`) | Admin UI for Ollama URL, model selection, Cloudflare Access headers, test connection/prompt/tool calling. |

### Layout, Preloader & Navigation
- **Root Layout (`app/layout.tsx`)**: Loads `Nunito` via `next/font/google`, wraps children in `<MoneyFlowPreloader />` (`components/shared/Preloader.tsx`) and `<AuthProvider />`.
- **Preloader (`components/shared/Preloader.tsx`)**: Full-screen animated intro using separate transparent logo assets (`/logo-mark.png`, `/logo-wordmark.png`), flowing gradient trails, concentric pulse ring, orbiting dots, and single gradient sweep bar. Auto-fades after ~1.55s and unmounts at ~2.05s.
- **Navigation Shell (`components/layout/AppShell.tsx` + `components/ui/sidebar.tsx`)**:
  - Uses a `framer-motion` collapsible hover sidebar (`74px` collapsed icon rail showing `/logo-mark.png` → `256px` expanded rail showing `/logo.png`).
  - Mobile uses a top bar with a slide-out full-screen drawer.
  - Enforces sign-in: when `ready && !session`, immediately calls `router.replace("/login")` and does not fetch entities.
  - Nav items: `Overview`, `Liquidity`, `Stress Check`, `Funding Plan`, `Approvals`, `Workflows`, `Audit Log`, plus conditional `LLM Settings` (`admin` only).
- **Shared UI (`components/shared/ui.tsx`)**: `StatusBadge`, `KpiCard`, `LoadingState`, `ErrorState`, `EmptyState`, `Panel` styled with `#844FC1` (purple), `#F8F9FA` (page bg), `#6C7293` (slate), `#21BF06` (green), `#3B86D1` (blue).

### API Client & Authentication Flow
- **`lib/api/client.ts`**: `apiRequest<T>(path, options, timeoutMs=30000)` prepends `NEXT_PUBLIC_API_BASE_URL` (default `http://localhost:8000/api/v1`), reads JWT from `localStorage["moneyflow_session"]`, attaches `Authorization: Bearer <token>`, uses `AbortController` timeout, and throws `ApiError(detail, status)`.
- **`lib/auth/AuthContext.tsx`**:
  - Stores active session under `localStorage["moneyflow_session"]` (cleans legacy `liquidityos_session` on logout).
  - **Sign Up (`signup`)**: Prototype client-side account registry stored in `localStorage["moneyflow_users"]` with SHA-256 password hash, then calls `POST /api/v1/auth/token` to obtain a FastAPI JWT.
  - **Sign In (`login`)**: Verifies password if username/email exists in `moneyflow_users`, then calls `POST /api/v1/auth/token`.

### Frontend Page → Backend Endpoint Mapping

| Page | Backend Endpoints Called |
|---|---|
| `/login` | `POST /api/v1/auth/token` |
| `AppShell` (all protected pages) | `GET /api/v1/entities` |
| `/dashboard` | `GET /entities/{id}/accounts`, `GET /entities/{id}/liquidity-positions?limit=90`, `GET /stress-assessments?entity_id=`, `GET /approvals?entity_id=`, `GET /funding-strategies?entity_id=`, `GET /workflows/executions?limit=100` |
| `/liquidity` | `GET /entities/{id}/accounts`, `GET /entities/{id}/transactions?limit=`, `POST /reconciliation/run`, `POST /agents/liquidity/run` |
| `/stress` | `GET /models`, `GET /ml/anomalies?entity_id=`, `GET /stress-assessments?entity_id=`, `POST /ml/forecast`, `POST /ml/anomalies/detect`, `POST /agents/stress/run` |
| `/funding` | `GET /entities/{id}/funding-sources`, `GET /entities/{id}/collateral`, `POST /funding/compare`, `POST /funding/optimise`, `POST /agents/funding/run` |
| `/treasury` | `GET /approvals?entity_id=`, `GET /treasury-actions?entity_id=`, `POST /approvals/{id}/decision`, `POST /treasury/actions/simulate`, `POST /agents/treasury/run` |
| `/workflows` | `GET /integrations/agentiqx/health`, `GET /workflows/executions?limit=100`, `GET /orchestrator/runs?entity_id=`, `POST /orchestrator/analyze` |
| `/audit` | `GET /audit-logs?limit=200` |
| `/settings/llm` | `GET /settings/llm/health`, `GET/PUT /settings/llm`, `POST /settings/llm/test`, `GET /settings/llm/models`, `POST /settings/llm/test-prompt`, `POST /settings/llm/test-tool` |

### How Agent Results Are Displayed
- `components/shared/AgentExecutionPanel.tsx` posts `{ prompt, entity_id, ...extraBody }` with a `120000ms` timeout to the page's agent endpoint.
- Displays `trace_id`, `tool_calls_count`, `iterations`, a `StatusBadge` for `status`, error banner if failed (`error_code` / `error_message`), and `final_output` narrative text.

---

## 3. Backend Architecture

### Entry Point (`backend/app/main.py`)
- `create_app()` loads `Settings` (`app/core/config.py`).
- **Hard safety lock**: raises `RuntimeError` at startup if `ENABLE_LIVE_BANKING_EXECUTION` is `True`.
- Configures CORS for `http://localhost:3000` and `http://127.0.0.1:3000` with `allow_credentials=True`.
- Mounts `api_router` under `settings.api_v1_prefix` (`/api/v1`), OpenAPI at `/api/v1/openapi.json`, Swagger UI at `/docs`, ReDoc at `/redoc`.

### Router Structure (`backend/app/api/v1/router.py`)
17 routers registered on `api_router`:
- **Health & Monitoring:** `health.py` (`GET /health`, `GET /integrations/agentiqx/health`)
- **Analyses & Optional AgentiQX:** `analyses.py`, `workflows.py`, `webhooks.py`, `agent_tools.py`
- **Financial Data (Phase 3):** `financial_data.py`
- **Domain Engines:** `reconciliation.py` (WF1), `ml.py` (WF2), `funding.py` (WF3), `governance.py` (WF4 + `/auth/token` + `/audit-logs`)
- **Code-Based Agents & Orchestrator:** `liquidity_agent.py`, `stress_agent.py`, `funding_agent.py`, `treasury_agent.py`, `agent_traces.py`, `orchestrator.py`
- **LLM Admin:** `llm_settings.py`

### Service & Data-Access Layer
- **No separate Repository class layer:** Data access uses SQLAlchemy 2.0 `Session` (`get_db()` in `app/db/session.py`) directly inside routers, services, and agent tool closures.
- **Services (`app/services/`):**
  - `reconciliation_engine.py`: Deterministic WF1 reconciliation & report retrieval.
  - `orchestrator.py`: `ensure_entity()`, `record_audit_event()`, and `WorkflowOrchestrator` (for optional AgentiQX workflow calls).
  - `synthetic_data.py`: Deterministic synthetic dataset generator (`seed=42`, 90 days).
- **Domain Engines:** `app/ml_engine/` (WF2) and `app/optimisation/` (WF3).

### Authentication & RBAC Summary
- `app/core/jwt_auth.py`: Pure stdlib HS256 JWT creation/verification (`create_access_token`, `decode_access_token`, `get_current_user`, `require_roles`).
- `app/core/security.py`: `verify_service_api_key` (constant-time `hmac.compare_digest` on `X-Service-API-Key` or Bearer) for `/agent-tools/*`, and `verify_webhook_signature` (HMAC-SHA256) for `/webhooks/agentiqx/{workflow_key}`.
- **Note on dev compatibility:** Several read endpoints (`GET /entities*`, `GET /approvals`, `GET /approvals/{id}`, `GET /audit-logs`, `GET /workflows/executions`, `GET /orchestrator/runs*`, `GET /reconciliation/*`, `GET /ml/*`, `GET /funding/strategies/*`) and legacy write endpoints (`POST /reconciliation/run`, `POST /ml/*`, `POST /funding/*`, `POST /workflows/{key}/execute`) do **not** attach `require_roles` in the inspected code. All agent run endpoints, `POST /orchestrator/analyze`, `POST /approvals/{id}/decision`, `POST /treasury/actions/simulate`, `/agents/traces*`, and `/settings/llm*` (except `/health`) **do** enforce JWT + RBAC.

---

## 4. Four-Agent Architecture

All four agents share `BaseAgent` (`backend/app/agents/base_agent.py`):
- Bounded loop: `max_iterations=4`, `max_tool_calls=8`, `timeout_seconds=60.0` (note: lower than Ollama's `120.0s` default timeout).
- Resolves LLM via `OllamaProvider.get_chat_model()` (`langchain_ollama.ChatOllama`) and binds tools with `model.bind_tools(tools)`.
- Appends read-only authoritative execution context (`agent_id`, `entity_id`, `user_id`, `user_role`, `run_id`) to the system prompt.
- Emits ordered trace events into PostgreSQL via `TraceService`.
- **Input Schema:** `AgentRequest` (`agent_id`, `input`, `context: AgentContext`, `run_id`).
- **Output Schema:** `AgentResult` (`trace_id`, `agent_id`, `run_id`, `status`, `final_output`, `tool_calls_count`, `iterations`, `error_code`, `error_message`).

### 4.1 Liquidity Intelligence Agent (WF1)
- **Agent ID:** `liquidity_intelligence_agent`
- **Source & Prompt:** `backend/app/agents/definitions/liquidity_agent.py` (`LIQUIDITY_SYSTEM_PROMPT`, factory `create_liquidity_agent`)
- **BaseAgent Inheritance:** Returns configured `BaseAgent` instance (composition via factory, not subclass).
- **API Endpoint:** `POST /api/v1/agents/liquidity/run` (`require_roles("treasury_analyst","treasury_approver","auditor","admin")`; `allow_reconciliation_execution` forced `false` for `auditor`)
- **Registered Tools (`backend/app/agents/tools/liquidity_tools.py`):**

| Tool Name | Args Schema | Backend Service / ORM Queried | Gated? |
|---|---|---|---|
| `get_liquidity_position` | `GetLiquidityPositionArgs` | `BankAccount`, `LiquidityPosition` (uses `_parse_optional_date` fix) | Read-only |
| `get_reconciliation_report` | `GetReconciliationByRunArgs` | `reconciliation_engine.get_reconciliation_report()` | Read-only |
| `get_reconciliation_exceptions` | `GetReconciliationByRunArgs` | `reconciliation_engine.get_reconciliation_report()` (exceptions subset) | Read-only |
| `get_liquidity_summary` | `GetLiquidityPositionArgs` | `BankAccount`, `LiquidityPosition`, `AuditLog` | Read-only |
| `run_liquidity_reconciliation` | `RunReconciliationArgs` | `reconciliation_engine.run_reconciliation()` | Requires `allow_reconciliation_execution=True` |

- **Actual Execution Status:** **Implemented, Unit-Tested & Live-Verified** (`TRC-8D80869221A7`, `TRC-9264B4331E9D` after `_parse_optional_date` fix).

### 4.2 Stress Intelligence Agent (WF2)
- **Agent ID:** `stress_intelligence_agent`
- **Source & Prompt:** `backend/app/agents/definitions/stress_agent.py` (`STRESS_SYSTEM_PROMPT`, factory `create_stress_agent`)
- **BaseAgent Inheritance:** Factory returning `BaseAgent` instance.
- **API Endpoint:** `POST /api/v1/agents/stress/run` (`allow_analytical_execution` forced `false` for `auditor`)
- **Registered Tools (`backend/app/agents/tools/stress_tools.py`):**

| Tool Name | Args Schema | Backend Service / ORM Queried | Gated? |
|---|---|---|---|
| `get_liquidity_forecast` | `GetByRunOrEntityArgs` | `ForecastResult`, `ModelVersion` | Read-only |
| `get_liquidity_anomalies` | `GetByRunOrEntityArgs` | `AnomalyRecord` | Read-only |
| `get_stress_assessment` | `GetStressAssessmentArgs` | `StressAssessment` | Read-only |
| `run_liquidity_forecast` | `RunForecastArgs` | `ml_engine.pipeline.run_forecast_pipeline()` | Requires `allow_analytical_execution=True` |
| `run_liquidity_anomaly_detection` | `RunAnomalyArgs` | `ml_engine.pipeline.run_anomaly_pipeline()` | Requires `allow_analytical_execution=True` |
| `assess_liquidity_stress` | `AssessStressArgs` | `ml_engine.pipeline.run_stress_assessment_pipeline()` | Requires `allow_analytical_execution=True` |

- **Actual Execution Status:** **Implemented, Unit-Tested & Live-Verified** (`TRC-8D955EC3A7AF`).

### 4.3 Funding Strategy Agent (WF3)
- **Agent ID:** `funding_strategy_agent`
- **Source & Prompt:** `backend/app/agents/definitions/funding_agent.py` (`FUNDING_SYSTEM_PROMPT`, factory `create_funding_agent`)
- **BaseAgent Inheritance:** Factory returning `BaseAgent` instance.
- **API Endpoint:** `POST /api/v1/agents/funding/run` (`allow_optimisation_execution` forced `false` for `auditor`)
- **Registered Tools (`backend/app/agents/tools/funding_tools.py`):**

| Tool Name | Args Schema | Backend Service / ORM Queried | Gated? |
|---|---|---|---|
| `get_funding_sources` | `EntityOnlyArgs` | `FundingSource` | Read-only |
| `get_collateral_positions` | `EntityOnlyArgs` | `CollateralRecord` | Read-only |
| `get_funding_requirements_from_stress` | `StressRequirementArgs` | `StressAssessment`, `optimisation.bridge.build_wf2_to_wf3_payload()` | Read-only |
| `get_funding_strategy` | `GetFundingStrategyArgs` | `FundingStrategy` | Read-only |
| `compare_funding_strategies` | `OptimiseFundingArgs` | `bridge.load_entity_funding_options()`, `solve_greedy_baseline()`, `solve_constrained_milp()` | Read-only |
| `optimise_funding_strategy` | `OptimiseFundingArgs` | Same solvers + persists `FundingStrategy` & `AnalysisRun` + audit | Requires `allow_optimisation_execution=True` |

- **Actual Execution Status:** **Implemented, Unit-Tested & Live-Verified** (`TRC-41C3C85DC5A9`).

### 4.4 Treasury Coordination Agent (WF4)
- **Agent ID:** `treasury_coordination_agent`
- **Source & Prompt:** `backend/app/agents/definitions/treasury_agent.py` (`TREASURY_SYSTEM_PROMPT`, factory `create_treasury_agent`)
- **BaseAgent Inheritance:** Factory returning `BaseAgent` instance.
- **API Endpoint:** `POST /api/v1/agents/treasury/run` (`allow_proposal_creation` and `allow_simulation_execution` forced `false` for `auditor`)
- **Registered Tools (`backend/app/agents/tools/treasury_tools.py`):**

| Tool Name | Args Schema | Backend Service / ORM Queried | Gated? |
|---|---|---|---|
| `get_treasury_actions` | `EntityOnlyArgs` | `TreasuryAction` | Read-only |
| `get_pending_approvals` | `EntityOnlyArgs` | `ApprovalRequest` | Read-only |
| `get_approval_status` | `ApprovalIdArgs` | `ApprovalRequest` | Read-only |
| `validate_treasury_action` | `ApprovalIdArgs` | Validates status, `decided_by`, SoD rules on `ApprovalRequest` | Read-only |
| `prepare_treasury_action` | `PrepareActionArgs` | Creates pending `ApprovalRequest` for `FundingStrategy` + audit | Requires `allow_proposal_creation=True` |
| `simulate_approved_action` | `SimulateApprovedArgs` | Verifies `status='approved'` + creates `TreasuryAction(simulation_only=True)` + audit | Requires `allow_simulation_execution=True` |

- **Safety Guarantee:** **No `approve` or `reject` tool exists** in `treasury_tools.py`. Human decisions occur solely via `POST /api/v1/approvals/{approval_id}/decision`.
- **Actual Execution Status:** **Implemented, Unit-Tested & Live-Verified** (`TRC-06950560ECF4`).

---

## 5. Central Orchestration

- **Source File:** `backend/app/agents/agent_orchestrator.py` (`AgentOrchestrator`)
- **API Endpoints:** `POST /api/v1/orchestrator/analyze` (JWT + RBAC), `GET /api/v1/orchestrator/runs`, `GET /api/v1/orchestrator/runs/{run_id}`
- **Supported Modes (`OrchestrationMode`):**
  1. `analyse_only` — Runs WF1 → WF2 → `completed` (the **only** mode permitted for `auditor`).
  2. `funding_analysis` — Runs WF1 → WF2 → WF3 → `completed`.
  3. `prepare_approval` — Runs WF1 → WF2 → WF3 → WF4 (`prepare_treasury_action`) → `approval_pending` (never auto-approves or simulates).
  4. `simulate_approved_action` — Validates existing `approval_id` → `approved` → `simulate_approved_action` → `simulation_completed` → `completed`.

### Deterministic State Machine (`ALLOWED_TRANSITIONS`)
```text
pending -> running | failed
running -> liquidity_analysis_completed | approved | rejected | failed
liquidity_analysis_completed -> stress_analysis_completed | partially_completed | failed
stress_analysis_completed -> funding_analysis_completed | completed | partially_completed | failed
funding_analysis_completed -> approval_pending | completed | partially_completed | failed
approval_pending -> approved | rejected | completed | failed
approved -> simulation_completed | failed
rejected -> completed
simulation_completed -> completed
partially_completed, completed, failed -> (terminal)
```

### Data Passing, Idempotency, Failure & Tracing
- **Deterministic engines first, LLM optional:** Stages call tool registry functions directly (`execute_validated(...)`). Only when `include_agent_explanations=True` (and `llm_provider` is present) does `_optional_explain()` invoke the corresponding Ollama agent for narrative commentary.
- **Intermediate passing:** WF1 `latest_daily_position.closing_balance` (or `total_available_liquidity`) feeds WF2 `assess_liquidity_stress`; WF2 `shortfall` and `run_id` feed WF3 `get_funding_requirements_from_stress` & `optimise_funding_strategy`; WF3 `strategy_id` feeds WF4 `prepare_treasury_action`.
- **Idempotency:** Checks `OrchestrationRun.idempotency_key` before creating a new run; returns existing row on duplicate key.
- **Failure handling:** Catches exceptions, preserves already completed stage payloads, transitions to `partially_completed` (if prior stages exist) or `failed`, records `error_message` and audit event. No automatic stage retries in `AgentOrchestrator` (retries exist only inside `AgentiQXClient` for optional cloud calls).
- **Trace & Audit Linking:** Creates backing `AnalysisRun(run_id=ORCH-...)` and `OrchestrationRun(orchestration_run_id=ORCH-..., correlation_id=CORR-...)`. Stores per-stage `trace_ids_json` (`{"wf1": "TRC-...", ...}`) and logs `AuditLog` events at every transition.

---

## 6. Financial Engines

| Workflow | Module(s) | Deterministic Python Logic | LLM Involvement |
|---|---|---|---|
| **WF1 Reconciliation** | `app/services/reconciliation_engine.py` | `run_reconciliation()`, `get_reconciliation_report()`: matches bank accounts & transactions, detects duplicates, currency variances, unmatched items, computes balances & data quality status. | Narrative explanation only via `liquidity_intelligence_agent` |
| **WF2 Forecasting, Anomaly & Stress** | `app/ml_engine/pipeline.py`, `forecasting.py`, `ets_model.py`, `arima_model.py`, `xgboost_model.py`, `anomaly_detection.py`, `stress_classifier.py`, `features.py`, `preprocessing.py`, `evaluation.py` | Candidate comparison across ETS, ARIMA, and XGBoost (`evaluate_and_select_model`); Isolation Forest outlier detection (`detect_anomalies`); deterministic threshold classifier (`classify_liquidity_stress`). | Interpretation only via `stress_intelligence_agent` |
| **WF3 Funding Optimisation** | `app/optimisation/funding_solver.py`, `bridge.py` | `load_entity_funding_options()`, `build_wf2_to_wf3_payload()`, `solve_greedy_baseline()`, `solve_constrained_milp()` (SciPy MILP with Decimal validation, capacity, currency, and collateral haircut constraints). | Recommendation explanation only via `funding_strategy_agent` |
| **WF4 Governance & Simulation** | `app/api/v1/governance.py`, `app/agents/tools/treasury_tools.py`, `app/services/orchestrator.py` | HS256 JWT RBAC, Separation of Duties check (`requested_by != decided_by`), `simulation_only=True` & `live_execution_permitted=False` enforcement, `AuditLog` persistence. | Coordination & status summary only; **no LLM approval/rejection** |

---

## 7. Database Architecture

- **Alembic Migrations (`backend/alembic/versions/`):**
  1. `0001_m1_exec_tables` — Milestone 1 tables (`entities`, `analysis_runs`, `workflow_executions`, `audit_logs`)
  2. `0002_phase3_full_16_tables` — Extends `entities` and adds 12 financial/ML/funding/approval tables (total 16 core tables)
  3. `0003_phase7b2_agent_traces` — Adds `agent_traces` and `agent_trace_events`
  4. `0004_phase7b7_orchestration_runs` — **Current Head** — Adds `orchestration_runs`
- **Total Tables in PostgreSQL:** **20** (19 application tables + `alembic_version`).

### Entity-Relationship Diagram (Mermaid)
```mermaid
erDiagram
    entities ||--o{ bank_accounts : owns
    entities ||--o{ financial_transactions : owns
    bank_accounts ||--o{ financial_transactions : records
    entities ||--o{ liquidity_positions : tracks
    bank_accounts |o--o{ liquidity_positions : snapshot_of
    analysis_runs |o--o{ liquidity_positions : produces
    entities ||--o{ analysis_runs : runs
    analysis_runs ||--o{ workflow_executions : executes
    analysis_runs ||--o{ forecast_results : generates
    entities ||--o{ forecast_results : scoped_to
    model_versions |o--o{ forecast_results : version_used
    analysis_runs ||--o{ anomaly_records : detects
    entities ||--o{ anomaly_records : scoped_to
    bank_accounts |o--o{ anomaly_records : optional_acct
    model_versions |o--o{ anomaly_records : version_used
    analysis_runs ||--o{ stress_assessments : assesses
    entities ||--o{ stress_assessments : scoped_to
    entities ||--o{ funding_sources : holds
    entities ||--o{ collateral_records : holds
    funding_sources |o--o{ collateral_records : backs
    analysis_runs ||--o{ funding_strategies : computes
    entities ||--o{ funding_strategies : scoped_to
    analysis_runs ||--o{ approval_requests : creates
    entities ||--o{ approval_requests : scoped_to
    funding_strategies |o--o{ approval_requests : proposes
    analysis_runs ||--o{ treasury_actions : simulates
    entities ||--o{ treasury_actions : scoped_to
    funding_strategies |o--o{ treasury_actions : executes_sim
    approval_requests |o--o{ treasury_actions : authorized_by
    analysis_runs |o--o{ audit_logs : logs
    agent_traces ||--o{ agent_trace_events : contains
```

*Note:* `orchestration_runs` links logically to `analysis_runs` (same `ORCH-*` ID) and `agent_traces` (via `trace_ids_json`), without database-level foreign keys.

---

## 8. AI & External Integrations

- **Authoritative Runtime:** **Code-based FastAPI + Ollama agents** (`ORCHESTRATION_MODE=backend`). All four business agents run inside the FastAPI backend using `BaseAgent` + `OllamaProvider` + `langchain_ollama.ChatOllama`.
- **Ollama & Active Model Configuration:**
  - `OllamaProvider` (`app/agents/llm/ollama_provider.py`) persists runtime overrides in gitignored `backend/.runtime_llm_settings.json` (not populated with secrets here).
  - Active Docker env connects to `http://host.docker.internal:11434` with default model `llama3.2:3b` (also installed locally: `qwen3.5:4b`, `qwen3:4b`).
- **Cloudflare Tunnel Support:** **Implemented** in `OllamaProvider` and `/settings/llm` — supports `.trycloudflare.com` in `LLM_ALLOWED_HOSTS` and optional Cloudflare Access Client ID/Secret headers (secret encrypted at rest via Fernet).
- **AgentiQX Integration (`app/integrations/agentiqx/`):**
  - Supports `langflow_run` and `envelope` request formats.
  - **Health Check (`GET /api/v1/integrations/agentiqx/health`):** Returns `configured_no_health_url` (`AGENTIQX_HEALTH_URL` unset; `AGENTIQX_INTEGRATION_FLOW_ID` unset; `wf1`, `wf2`, `wf3`, `wf4`, `ollama_reference` flow IDs/URLs configured).
  - **Live WF1 Status:** Verified live (`EXEC-7CBFBEE163E5`, HTTP `200`, `completed`), returning warning `"Prototype: account-level reconciliation and data quality checks are not configured"`.
  - **WF3 Status:** **Externally blocked** (documented HTML WAF `HTTP 403` on cloud AgentiQX endpoint); intentionally not probed.
  - **Upgraded Local Components (`agentiqx_components/`):** Ready locally (`wf1`–`wf4`, `envelope_validator.py`, `chat_ollama_component.py`), **not deployed** to live AgentiQX canvases.

---

## 9. Security & Governance

- **JWT Authentication:** Stdlib HS256 JWT (`iat`, `exp`, `sub`, `role`), default 60-minute expiry. Identity is derived strictly from token claims, never LLM text.
- **User Roles:** `treasury_analyst`, `treasury_approver`, `auditor`, `admin`.
- **Entity-Level Scoping:** Every agent tool checks `_check_entity(requested, authorised_entity_id)` and raises `EntityScopeError` on mismatch.
- **Tool Isolation:** Each agent receives its own isolated `ToolRegistry`. Execution tools default to disabled unless explicitly enabled per request; `auditor` cannot enable them.
- **Approval & Separation of Duties:** Only `treasury_approver` or `admin` can call `POST /api/v1/approvals/{approval_id}/decision`; requester cannot approve/reject their own request (`HTTP 403`). No LLM approve/reject tool exists.
- **Simulation Restrictions:** `ENABLE_LIVE_BANKING_EXECUTION=false` is enforced at startup (`RuntimeError` if `True`). `TreasuryAction` and `OrchestrationRun` enforce `simulation_only=True`, `live_execution_permitted=False`.
- **Secret Management:** SSRF allow-list (`LLM_ALLOWED_HOSTS`) blocks metadata IPs (`169.254.169.254`, `metadata.google.internal`) and unlisted hosts. Cloudflare Access secrets are Fernet-encrypted at rest and masked on GET responses. Trace events redact secrets.
- **Audit & Tracing:** Ordered `agent_traces` / `agent_trace_events` (admin-only API) and `audit_logs` persist lifecycle, tool, approval, and orchestration transitions.

---

## 10. Deployment Architecture

- **Frontend Hosting:** Local Next.js dev server (`http://localhost:3000`). No cloud deployment manifest in repo.
- **Backend Hosting:** Local Docker container `liquidityos-backend` (`backend/Dockerfile`, `python:3.12-slim`, `libgomp1` for XGBoost) exposing `8000:8000`. Runs `alembic upgrade head && python -m app.scripts.seed_synthetic_data && uvicorn app.main:app --host 0.0.0.0 --port 8000`.
- **PostgreSQL Hosting:** Local Docker container `liquidityos-postgres` (`postgres:16-alpine`) mapped to host port `5433` (`5432` internal), persisted on Docker volume `postgres_data`.
- **Ollama Connectivity:** Host Ollama (`11434`) reached from Docker via `http://host.docker.internal:11434` (allowed in `LLM_ALLOWED_HOSTS`).
- **Required Configuration Variable Names (from `.env.example`, no values):**
  - Application: `APP_NAME`, `APP_ENV`, `APP_VERSION`, `DEBUG`, `LOG_LEVEL`, `ORCHESTRATION_MODE`
  - Security: `SERVICE_API_KEY`, `WEBHOOK_SIGNING_SECRET`, `JWT_SECRET_KEY`, `JWT_ALGORITHM`, `JWT_ACCESS_TOKEN_EXPIRE_MINUTES`
  - Database/Cache: `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB`, `POSTGRES_HOST`, `POSTGRES_PORT`, `DATABASE_URL`, `REDIS_URL`
  - AgentiQX: `AGENTIQX_BASE_URL`, `AGENTIQX_API_KEY`, `AGENTIQX_AUTH_HEADER`, `AGENTIQX_AUTH_SCHEME`, `AGENTIQX_REQUEST_FORMAT`, `AGENTIQX_OUTPUT_TYPE`, `AGENTIQX_TIMEOUT_SECONDS`, `AGENTIQX_MAX_RETRIES`, `AGENTIQX_RETRY_BACKOFF_SECONDS`, `AGENTIQX_VERIFY_SSL`, `AGENTIQX_HEALTH_URL`, `AGENTIQX_EXECUTION_STATUS_URL_TEMPLATE`, `AGENTIQX_CALLBACK_BASE_URL`, `AGENTIQX_INTEGRATION_FLOW_ID`, `AGENTIQX_INTEGRATION_INVOKE_URL`, `AGENTIQX_OLLAMA_REFERENCE_FLOW_ID`, `AGENTIQX_OLLAMA_REFERENCE_INVOKE_URL`
  - Ollama / LLM: `OLLAMA_BASE_URL`, `OLLAMA_DEFAULT_MODEL`, `OLLAMA_TIMEOUT_SECONDS`, *(plus in `config.py` / `docker-compose.yml`: `LLM_SETTINGS_ENCRYPTION_KEY`, `LLM_ALLOWED_HOSTS`, `LLM_SETTINGS_PATH`)*
  - Safety: `ENABLE_LIVE_BANKING_EXECUTION`

---

## 11. Verification Evidence (Actual Observed Results)

| Check | Result | Notes |
|---|---|---|
| **Backend Non-Integration Tests** | **46 passed, 0 failed** (`pytest -m "not integration"`) | 42 passed initially + 4/4 passed after copying `agentiqx_components/` into container; 8 integration tests deselected. |
| **Frontend Typecheck** | **Passed** (`npm run typecheck`, exit `0`) | Re-verified after all UI, logo, preloader, sidebar, and JWT client fixes. |
| **Production Build (`npm run build`)** | **Not re-run in this session** | Referenced as previously passing in `README.md`; not re-executed here to avoid disturbing running `next dev`. |
| **Alembic Migrations** | **Head `0004_phase7b7_orch_runs`** | All 4 migrations applied cleanly; 20 tables present and synthetic seed verified (1 entity, 3 accounts, 360 txns, 90 positions, etc.). |
| **Live Agent Tests (Ollama `llama3.2:3b`)** | **4/4 completed** | `TRC-8D80869221A7` (WF1, `2.47s`), `TRC-8D955EC3A7AF` (WF2, `1.81s`), `TRC-41C3C85DC5A9` (WF3, `4.73s`), `TRC-06950560ECF4` (WF4, `3.68s`), plus post-fix WF1 `TRC-9264B4331E9D`. |
| **Live Orchestration Test** | **Passed (`analyse_only`)** | `ORCH-E5351056D116`, `current_state=completed`, `simulation_only=true`, `live_execution_permitted=false`. |
| **Live AgentiQX WF1 Test** | **Passed** | `EXEC-7CBFBEE163E5`, HTTP `200`, `status=completed` (prototype canvas warning). |
| **Render / Cloud Deployment** | **Not configured / Not verified** | No deployment manifests present. |

---

## 12. Known Limitations

1. **AgentiQX WF3 WAF blocker:** Cloud WF3 calls hit an external WAF `HTTP 403`; code-based FastAPI WF3 is authoritative.
2. **Prototype AgentiQX canvases:** Local upgraded scripts in `agentiqx_components/` are not deployed to live AgentiQX canvases.
3. **Unauthenticated dev endpoints:** Several read routes and legacy engine trigger routes lack `require_roles` JWT checks (must be hardened before shared/production deployment).
4. **Client-side Sign Up store:** `AuthContext` stores registered demo users in browser `localStorage` (`moneyflow_users`); no backend user registration table exists.
5. **Timeout mismatch:** `BaseAgent.timeout_seconds` defaults to `60.0s`, lower than Ollama's `120.0s` default timeout (cold model loads can hit timeouts).
6. **Small local LLM accuracy:** `llama3.2:3b` can pass string `"null"` for optional dates (mitigated in `liquidity_tools.py`) or hallucinate account balance prose — always verify numbers against structured backend tables/tool outputs.
7. **Synthetic data horizon:** 90 days of deterministic synthetic history (`is_synthetic=true`) is prototype-only.
8. **Deprecation warnings:** Pandas `dayofweek` and Starlette `HTTP_422_UNPROCESSABLE_ENTITY` warnings observed in pytest.
9. **No cloud deployment config:** No `render.yaml`, `vercel.json`, or CI/CD workflows exist in the repository.

---

## 13. Architecture Diagrams

### 13.1 Overall System Architecture
```mermaid
flowchart TB
    User["User Browser (Analyst / Approver / Auditor / Admin)"]
    FE["Next.js 15 Frontend (Port 3000)<br/>Preloader + Collapsible Sidebar + Recharts"]
    BE["FastAPI Backend (Docker, Port 8000)<br/>JWT/RBAC + REST Routers + Safety Locks"]
    Orch["AgentOrchestrator<br/>Deterministic State Machine (WF1-WF4)"]
    Agents["4 Code-Based Agents (BaseAgent)<br/>WF1 / WF2 / WF3 / WF4"]
    Engines["Deterministic Financial & ML Engines<br/>Recon | ETS/ARIMA/XGB/IF | SciPy MILP | Gov"]
    DB[("PostgreSQL 16 (Docker, Port 5433)<br/>20 Tables + Alembic 0004")]
    Ollama["Host Ollama (Port 11434)<br/>llama3.2:3b (via host.docker.internal)"]
    AgentiQX["Optional AgentiQX Cloud<br/>(WF1 verified; WF3 WAF 403)"]

    User --> FE
    FE -->|REST + Bearer JWT| BE
    BE --> Orch
    BE --> Agents
    BE --> Engines
    Orch --> Engines
    Orch -.->|optional explanations| Agents
    Agents --> Engines
    Agents -->|ChatOllama + SSRF allow-list| Ollama
    BE --> DB
    Orch --> DB
    Engines --> DB
    BE -.->|explicit /workflows/execute| AgentiQX
```

### 13.2 Agent Interaction & Orchestration Data Flow
```mermaid
sequenceDiagram
    actor U as Authenticated User
    participant API as FastAPI /orchestrator/analyze
    participant O as AgentOrchestrator
    participant WF1 as WF1 Liquidity Tools / Agent
    participant WF2 as WF2 Stress Tools / Agent
    participant WF3 as WF3 Funding Tools / Agent
    participant WF4 as WF4 Treasury Tools / Agent
    participant DB as PostgreSQL

    U->>API: POST mode + entity_id (Bearer JWT)
    API->>O: run_workflow(db, user, req)
    O->>DB: Create AnalysisRun & OrchestrationRun (pending -> running)
    O->>WF1: get_liquidity_position (+ optional reconciliation)
    WF1-->>O: position & closing_balance (+ optional trace_id)
    O->>DB: state=liquidity_analysis_completed + AuditLog
    O->>WF2: forecast + anomalies + assess_liquidity_stress
    WF2-->>O: risk_level & shortfall (+ optional trace_id)
    O->>DB: state=stress_analysis_completed + AuditLog
    opt mode in (funding_analysis, prepare_approval)
        O->>WF3: bridge + optimise_funding_strategy (MILP)
        WF3-->>O: strategy_id & allocation (+ optional trace_id)
        O->>DB: state=funding_analysis_completed + AuditLog
    end
    opt mode == prepare_approval
        O->>WF4: prepare_treasury_action (simulation_only=true)
        WF4-->>O: approval_id (pending human decision)
        O->>DB: state=approval_pending + AuditLog
    end
    O-->>U: OrchestrationRun JSON (stages, trace_ids, simulation_only=true)
```

---

## Key Supporting Source Files

- **Backend Entry & Config:** `backend/app/main.py`, `backend/app/core/config.py`, `backend/app/core/jwt_auth.py`, `backend/app/core/security.py`, `backend/app/api/v1/router.py`
- **Agents & Orchestrator:** `backend/app/agents/base_agent.py`, `backend/app/agents/agent_orchestrator.py`, `backend/app/agents/llm/ollama_provider.py`, `backend/app/agents/definitions/{liquidity,stress,funding,treasury}_agent.py`, `backend/app/agents/tools/{liquidity,stress,funding,treasury}_tools.py`, `backend/app/agents/tracing/{trace_models,trace_service}.py`, `backend/app/agents/orchestration_models.py`
- **Financial & ML Engines:** `backend/app/services/reconciliation_engine.py`, `backend/app/ml_engine/{pipeline,forecasting,ets_model,arima_model,xgboost_model,anomaly_detection,stress_classifier}.py`, `backend/app/optimisation/{funding_solver,bridge}.py`
- **Database & Migrations:** `backend/app/db/models.py`, `backend/app/db/session.py`, `backend/alembic/versions/0001..0004*.py`
- **AgentiQX Integration:** `backend/app/integrations/agentiqx/client.py`, `backend/app/api/v1/{health,workflows,webhooks,agent_tools}.py`, `agentiqx_components/`
- **Frontend:** `frontend/src/app/layout.tsx`, `frontend/src/app/login/page.tsx`, `frontend/src/app/{dashboard,liquidity,stress,funding,treasury,workflows,audit}/page.tsx`, `frontend/src/app/settings/llm/page.tsx`, `frontend/src/components/layout/AppShell.tsx`, `frontend/src/components/ui/sidebar.tsx`, `frontend/src/components/shared/{Preloader,AgentExecutionPanel,ui}.tsx`, `frontend/src/lib/api/{client,index}.ts`, `frontend/src/lib/auth/AuthContext.tsx`
- **Deployment:** `docker-compose.yml`, `backend/Dockerfile`, `backend/.dockerignore`, `.env.example`

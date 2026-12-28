# MoneyFlow cloud demo

Render serves the Next.js static export and FastAPI from one Docker web service, using a private PostgreSQL schema on Supabase. Redis remains optional and is not provisioned. The default deployment starts with deterministic simulation workflows until an admin connects local Ollama through the LLM Settings page. AgentiQX remains optional and the known WF3 external WAF error is not considered resolved.

## Required Supabase setup
Create a private schema named `liquidityos`, with a restricted PostgreSQL login that has USAGE/CREATE on that schema, no rights on unrelated tables, and search_path set to this schema. Do not expose it via the Supabase Data API. Create `liquidityos.app_memberships(user_id uuid primary key, role text, created_at timestamptz)` as a separate privileged owner. Grant the application SELECT only and restrict roles to treasury_analyst, treasury_approver, auditor, admin. Add memberships using confirmed Supabase Auth user IDs. No public self-registration grants MoneyFlow access.

Set DATABASE_URL using the Supabase session pooler address, the restricted user's credentials, psycopg3 (`postgresql+psycopg://`), and SSL (`sslmode=require`). Configure SUPABASE_URL and SUPABASE_PUBLISHABLE_KEY. Keep secrets outside version control. Do not use the main database owner credentials. The Docker entrypoint applies the existing Alembic migrations and idempotent synthetic seed before startup.

Production backend verifies Supabase user tokens with Auth and resolves the private membership on each request. Public login requires email/password, never chooses a privileged role from a browser request. Auditors are read-only; service routes use separate key/signature authentication. Never enable live banking execution. Configure a reachable, approved Ollama host separately when needed; local settings files are ephemeral on free Render.

Deployment checks: GET /api/v1/ready should return 200; GET /api/v1/entities without a token should return 401; log in with a confirmed and authorized account and verify the demo entity, deterministic workflows, and approval identity. Free compute may be too small for concurrent ML or MILP workloads; benchmark before using this as more than a demo.

## Connect local Ollama to the hosted app

1. On your Windows PC, open a terminal and run `ollama serve` if Ollama is not already running. Confirm the installed models with `ollama list`.
2. In the repository, run `python scripts/ollama_tunnel_proxy.py`. It displays a generated bearer access token and listens only on 127.0.0.1:11435. Keep that terminal open. You may set OLLAMA_TUNNEL_TOKEN beforehand to use an existing strong token.
3. In another terminal run `cloudflared tunnel --url http://127.0.0.1:11435`. Do not tunnel Ollama's unprotected port 11434. Copy the HTTPS URL.
4. Sign in to MoneyFlow as an authorized admin, navigate to LLM Settings, paste the HTTPS URL and protected proxy token, and select **Connect & discover models**.
5. Select an installed model and click **Activate model for all agents**. Test prompt generation and tool calling. The encrypted configuration is saved in the private Supabase schema and survives Render restarts.
6. Open the workflow orchestrator. It enables the configured LLM commentary by default, but authoritative calculations and approval gates stay deterministic. Individual agent panels use the same model.

Quick Tunnels are temporary; an operating PC, Ollama, the proxy and cloudflared are required. When the tunnel or token changes, reconnect and reselect the model. For stable production use, configure a named tunnel and Cloudflare Access service credentials, and allow-list the specific hostname in LLM_ALLOWED_HOSTS. Keep credentials out of Git and never expose port 11434 directly.

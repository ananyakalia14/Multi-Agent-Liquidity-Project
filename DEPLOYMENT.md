# MoneyFlow cloud demo

Render serves the Next.js static export and FastAPI from one Docker web service, using a private PostgreSQL schema on Supabase. Redis remains optional and is not provisioned. The default deployment starts with the deterministic simulation workflows; hosted Ollama is not configured. AgentiQX remains optional and the known WF3 external WAF error is not considered resolved.

## Required Supabase setup
Create a private schema named `liquidityos`, with a restricted PostgreSQL login that has USAGE/CREATE on that schema, no rights on unrelated tables, and search_path set to this schema. Do not expose it via the Supabase Data API. Create `liquidityos.app_memberships(user_id uuid primary key, role text, created_at timestamptz)` as a separate privileged owner. Grant the application SELECT only and restrict roles to treasury_analyst, treasury_approver, auditor, admin. Add memberships using confirmed Supabase Auth user IDs. No public self-registration grants MoneyFlow access.

Set DATABASE_URL using the Supabase session pooler address, the restricted user's credentials, psycopg3 (`postgresql+psycopg://`), and SSL (`sslmode=require`). Configure SUPABASE_URL and SUPABASE_PUBLISHABLE_KEY. Keep secrets outside version control. Do not use the main database owner credentials. The Docker entrypoint applies the existing Alembic migrations and idempotent synthetic seed before startup.

Production backend verifies Supabase user tokens with Auth and resolves the private membership on each request. Public login requires email/password, never chooses a privileged role from a browser request. Auditors are read-only; service routes use separate key/signature authentication. Never enable live banking execution. Configure a reachable, approved Ollama host separately when needed; local settings files are ephemeral on free Render.

Deployment checks: GET /api/v1/ready should return 200; GET /api/v1/entities without a token should return 401; log in with a confirmed and authorized account and verify the demo entity, deterministic workflows, and approval identity. Free compute may be too small for concurrent ML or MILP workloads; benchmark before using this as more than a demo.

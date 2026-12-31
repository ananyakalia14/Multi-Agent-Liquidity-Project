# MoneyFlow hosted synthetic demo
Render serves the Next.js static export and FastAPI using a private Supabase PostgreSQL schema. Configure the existing restricted database role and Supabase publishable key; do not use the database owner credentials. Set GROQ_API_KEY in Render's secret environment variables and GROQ_MODEL to a supported tool-calling model. The Groq endpoint is fixed server-side. No local Ollama or tunnel is required. The old persisted tunnel settings are no longer used.

## Authentication and roles
New accounts use Supabase email/password signup and verification. Users choose analyst, approver or read-only auditor for the synthetic demo. On first verified login, only the private MoneyFlow membership is provisioned through the restricted database function. Existing memberships are never overwritten. Admin must be assigned separately. No real banking execution is permitted. Keep Supabase Auth confirmation enabled; configure the MoneyFlow login URL as an allowed redirect without removing existing project URLs.

Migration for the verified demo membership function: see `supabase/migrations/moneyflow_verified_demo_signup.sql` (apply as a privileged owner, not through the restricted app login).

## Verification
The Render Docker build runs authentication/provider and WF1/WF2 regression tests before starting the service. Confirm /api/v1/ready returns 200 and unauthenticated protected routes return 401. After signing in, the admin AI Model Settings page exposes connection, prompt and tool-call diagnostics. Verify WF1–WF4 agents and the deterministic approval gates using synthetic records. The free service may cold-start and Groq free quotas are subject to provider limits.

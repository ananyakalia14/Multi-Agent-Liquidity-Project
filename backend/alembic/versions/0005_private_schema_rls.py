"""Protect cloud-only tables from unapproved Data API roles.

Revision ID: 0005_private_schema_rls
Revises: 0004_phase7b7_orch_runs
"""
from alembic import op
from app.core.config import get_settings

revision = "0005_private_schema_rls"
down_revision = "0004_phase7b7_orch_runs"
branch_labels = None
depends_on = None


def upgrade():
    if get_settings().database_schema == "liquidityos":
        op.execute("""
        DO $$
        DECLARE t record;
        BEGIN
          FOR t IN SELECT tablename FROM pg_tables
                   WHERE schemaname = 'liquidityos' AND tableowner = current_user
          LOOP
            EXECUTE format('ALTER TABLE liquidityos.%I ENABLE ROW LEVEL SECURITY', t.tablename);
            EXECUTE format('REVOKE ALL ON TABLE liquidityos.%I FROM PUBLIC, anon, authenticated', t.tablename);
          END LOOP;
        END $$;
        """)


def downgrade():
    # Keep cloud access restrictions on rollback.
    pass

"""Persist encrypted Ollama connection configuration for hosted deployments."""
from alembic import op
import sqlalchemy as sa
from app.core.config import get_settings

revision = "0006_llm_runtime_settings"
down_revision = "0005_private_schema_rls"
branch_labels = None
depends_on = None

def upgrade():
    op.create_table(
        "llm_runtime_settings",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("config", sa.JSON(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("id = 1", name="ck_llm_singleton"),
    )
    if get_settings().database_schema == "liquidityos":
        op.execute("ALTER TABLE liquidityos.llm_runtime_settings ENABLE ROW LEVEL SECURITY")
        op.execute("REVOKE ALL ON TABLE liquidityos.llm_runtime_settings FROM PUBLIC, anon, authenticated")

def downgrade():
    op.drop_table("llm_runtime_settings")

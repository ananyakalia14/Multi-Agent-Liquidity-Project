"""Phase 7B-7: add additive orchestration_runs table.

Revision ID: 0004_phase7b7_orch_runs
Revises: 0003_phase7b2_agent_traces
Create Date: 2026-12-27
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0004_phase7b7_orch_runs"
down_revision: str | None = "0003_phase7b2_agent_traces"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

JSONB_TYPE = sa.JSON().with_variant(postgresql.JSONB(), "postgresql")


def upgrade() -> None:
    op.create_table(
        "orchestration_runs",
        sa.Column("orchestration_run_id", sa.String(length=128), primary_key=True),
        sa.Column("correlation_id", sa.String(length=128), nullable=False),
        sa.Column("idempotency_key", sa.String(length=128), nullable=True, unique=True),
        sa.Column("entity_id", sa.String(length=128), nullable=False),
        sa.Column("mode", sa.String(length=64), nullable=False),
        sa.Column("requested_by", sa.String(length=128), nullable=False),
        sa.Column("requested_role", sa.String(length=64), nullable=False),
        sa.Column("current_state", sa.String(length=64), nullable=False, server_default="pending"),
        sa.Column("stages_json", JSONB_TYPE, nullable=False),
        sa.Column("trace_ids_json", JSONB_TYPE, nullable=False),
        sa.Column("error_stage", sa.String(length=64), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("simulation_only", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column(
            "live_execution_permitted", sa.Boolean(), nullable=False, server_default=sa.text("false")
        ),
        sa.Column("is_synthetic", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_orch_runs_correlation_id", "orchestration_runs", ["correlation_id"])
    op.create_index("ix_orch_runs_state", "orchestration_runs", ["current_state"])
    op.create_index("ix_orch_runs_entity_created", "orchestration_runs", ["entity_id", "created_at"])


def downgrade() -> None:
    op.drop_table("orchestration_runs")

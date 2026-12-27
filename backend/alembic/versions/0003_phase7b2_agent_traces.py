"""Phase 7B-2: add additive agent_traces and agent_trace_events tables.

Revision ID: 0003_phase7b2_agent_traces
Revises: 0002_phase3_full_16_tables
Create Date: 2026-12-27
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0003_phase7b2_agent_traces"
down_revision: str | None = "0002_phase3_full_16_tables"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

JSONB_TYPE = sa.JSON().with_variant(postgresql.JSONB(), "postgresql")


def upgrade() -> None:
    op.create_table(
        "agent_traces",
        sa.Column("trace_id", sa.String(length=128), primary_key=True),
        sa.Column("agent_id", sa.String(length=128), nullable=False),
        sa.Column("run_id", sa.String(length=128), nullable=True),
        sa.Column("entity_id", sa.String(length=128), nullable=False),
        sa.Column("user_id", sa.String(length=128), nullable=False),
        sa.Column("user_role", sa.String(length=64), nullable=False),
        sa.Column("correlation_id", sa.String(length=128), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="running"),
        sa.Column("iterations", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("tool_calls_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("error_code", sa.String(length=64), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_agent_traces_agent_id", "agent_traces", ["agent_id"])
    op.create_index("ix_agent_traces_entity_id", "agent_traces", ["entity_id"])
    op.create_index("ix_agent_traces_status", "agent_traces", ["status"])
    op.create_index("ix_agent_traces_run_id", "agent_traces", ["run_id"])
    op.create_index("ix_agent_traces_agent_created", "agent_traces", ["agent_id", "started_at"])

    op.create_table(
        "agent_trace_events",
        sa.Column("event_id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "trace_id",
            sa.String(length=128),
            sa.ForeignKey("agent_traces.trace_id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("agent_id", sa.String(length=128), nullable=False),
        sa.Column("event_sequence", sa.Integer(), nullable=False),
        sa.Column("event_type", sa.String(length=64), nullable=False),
        sa.Column("timestamp", sa.DateTime(timezone=True), nullable=False),
        sa.Column("duration_ms", sa.Float(), nullable=True),
        sa.Column("tool_name", sa.String(length=128), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=True),
        sa.Column("error_info", sa.Text(), nullable=True),
        sa.Column("metadata_json", JSONB_TYPE, nullable=False),
    )
    op.create_index("ix_agent_trace_events_trace_id", "agent_trace_events", ["trace_id"])
    op.create_index("ix_agent_trace_events_event_type", "agent_trace_events", ["event_type"])
    op.create_index(
        "ix_agent_trace_events_trace_seq", "agent_trace_events", ["trace_id", "event_sequence"]
    )


def downgrade() -> None:
    op.drop_table("agent_trace_events")
    op.drop_table("agent_traces")

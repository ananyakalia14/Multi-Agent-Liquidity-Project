"""Milestone 1: create entities, analysis_runs, workflow_executions, audit_logs.

Revision ID: 0001_m1_exec_tables
Revises:
Create Date: 2026-12-26
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0001_m1_exec_tables"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "entities",
        sa.Column("entity_id", sa.String(length=128), primary_key=True),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("base_currency", sa.String(length=3), nullable=False, server_default="USD"),
        sa.Column("is_synthetic", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )

    op.create_table(
        "analysis_runs",
        sa.Column("run_id", sa.String(length=128), primary_key=True),
        sa.Column(
            "entity_id",
            sa.String(length=128),
            sa.ForeignKey("entities.entity_id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="created"),
        sa.Column("orchestration_mode", sa.String(length=32), nullable=False, server_default="backend"),
        sa.Column("scenario", sa.String(length=128), nullable=True),
        sa.Column("is_synthetic", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("idempotency_key", sa.String(length=128), nullable=True, unique=True),
        sa.Column("input_payload", sa.JSON(), nullable=False),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_analysis_runs_entity_id", "analysis_runs", ["entity_id"])
    op.create_index("ix_analysis_runs_status", "analysis_runs", ["status"])

    op.create_table(
        "workflow_executions",
        sa.Column("execution_id", sa.String(length=128), primary_key=True),
        sa.Column(
            "run_id",
            sa.String(length=128),
            sa.ForeignKey("analysis_runs.run_id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("workflow_key", sa.String(length=32), nullable=False),
        sa.Column("flow_id", sa.String(length=255), nullable=True),
        sa.Column("invoke_url_configured", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("external_execution_id", sa.String(length=255), nullable=True),
        sa.Column("idempotency_key", sa.String(length=128), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="pending"),
        sa.Column("http_status_code", sa.Integer(), nullable=True),
        sa.Column("request_payload", sa.JSON(), nullable=False),
        sa.Column("result_payload", sa.JSON(), nullable=True),
        sa.Column("warnings", sa.JSON(), nullable=False),
        sa.Column("errors", sa.JSON(), nullable=False),
        sa.Column("execution_metadata", sa.JSON(), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("idempotency_key", name="uq_workflow_executions_idempotency_key"),
    )
    op.create_index("ix_workflow_executions_run_id", "workflow_executions", ["run_id"])
    op.create_index("ix_workflow_executions_workflow_key", "workflow_executions", ["workflow_key"])
    op.create_index("ix_workflow_executions_status", "workflow_executions", ["status"])
    op.create_index(
        "ix_workflow_executions_external_execution_id",
        "workflow_executions",
        ["external_execution_id"],
    )
    op.create_index(
        "ix_workflow_executions_run_wf",
        "workflow_executions",
        ["run_id", "workflow_key"],
    )

    op.create_table(
        "audit_logs",
        sa.Column("audit_id", sa.String(length=128), primary_key=True),
        sa.Column(
            "run_id",
            sa.String(length=128),
            sa.ForeignKey("analysis_runs.run_id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("workflow_id", sa.String(length=64), nullable=True),
        sa.Column("action_id", sa.String(length=128), nullable=True),
        sa.Column("approval_reference", sa.String(length=128), nullable=True),
        sa.Column("event_type", sa.String(length=128), nullable=False),
        sa.Column("actor", sa.String(length=128), nullable=False, server_default="system"),
        sa.Column("previous_state", sa.String(length=64), nullable=True),
        sa.Column("new_state", sa.String(length=64), nullable=True),
        sa.Column("details", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_audit_logs_run_id", "audit_logs", ["run_id"])
    op.create_index("ix_audit_logs_workflow_id", "audit_logs", ["workflow_id"])
    op.create_index("ix_audit_logs_action_id", "audit_logs", ["action_id"])
    op.create_index("ix_audit_logs_event_type", "audit_logs", ["event_type"])
    op.create_index("ix_audit_logs_created_at", "audit_logs", ["created_at"])


def downgrade() -> None:
    op.drop_table("audit_logs")
    op.drop_table("workflow_executions")
    op.drop_table("analysis_runs")
    op.drop_table("entities")

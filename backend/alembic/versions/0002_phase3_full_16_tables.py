"""Phase 3: extend entities and add remaining 12 financial/ML/funding/approval tables.

Revision ID: 0002_phase3_full_16_tables
Revises: 0001_m1_exec_tables
Create Date: 2026-12-27
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0002_phase3_full_16_tables"
down_revision: str | None = "0001_m1_exec_tables"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

JSONB_TYPE = sa.JSON().with_variant(postgresql.JSONB(), "postgresql")


def upgrade() -> None:
    # Extend existing entities table non-destructively.
    op.add_column(
        "entities",
        sa.Column("entity_type", sa.String(length=64), nullable=False, server_default="synthetic_bank"),
    )
    op.add_column(
        "entities",
        sa.Column("country_code", sa.String(length=2), nullable=False, server_default="US"),
    )
    op.add_column(
        "entities",
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
    )

    op.create_table(
        "bank_accounts",
        sa.Column("account_id", sa.String(length=128), primary_key=True),
        sa.Column(
            "entity_id",
            sa.String(length=128),
            sa.ForeignKey("entities.entity_id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("account_number", sa.String(length=64), nullable=False),
        sa.Column("account_name", sa.String(length=255), nullable=False),
        sa.Column("account_type", sa.String(length=64), nullable=False, server_default="nostro"),
        sa.Column("currency", sa.String(length=3), nullable=False, server_default="USD"),
        sa.Column("opening_balance", sa.Numeric(20, 2), nullable=False, server_default="0.00"),
        sa.Column("current_balance", sa.Numeric(20, 2), nullable=False, server_default="0.00"),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="active"),
        sa.Column("is_synthetic", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("entity_id", "account_number", name="uq_bank_accounts_entity_number"),
    )
    op.create_index("ix_bank_accounts_entity_id", "bank_accounts", ["entity_id"])
    op.create_index("ix_bank_accounts_entity_currency", "bank_accounts", ["entity_id", "currency"])

    op.create_table(
        "financial_transactions",
        sa.Column("transaction_id", sa.String(length=128), primary_key=True),
        sa.Column(
            "entity_id",
            sa.String(length=128),
            sa.ForeignKey("entities.entity_id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "account_id",
            sa.String(length=128),
            sa.ForeignKey("bank_accounts.account_id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("direction", sa.String(length=16), nullable=False),
        sa.Column("amount", sa.Numeric(20, 2), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False, server_default="USD"),
        sa.Column("category", sa.String(length=64), nullable=False),
        sa.Column("counterparty", sa.String(length=255), nullable=True),
        sa.Column("value_date", sa.Date(), nullable=False),
        sa.Column("settlement_status", sa.String(length=32), nullable=False, server_default="settled"),
        sa.Column("is_expected", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("is_anomaly_injected", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("scenario_tag", sa.String(length=64), nullable=True),
        sa.Column("metadata_json", JSONB_TYPE, nullable=False),
        sa.Column("is_synthetic", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_fin_tx_entity_date", "financial_transactions", ["entity_id", "value_date"])
    op.create_index("ix_fin_tx_account_date", "financial_transactions", ["account_id", "value_date"])
    op.create_index(
        "ix_fin_tx_direction_status", "financial_transactions", ["direction", "settlement_status"]
    )
    op.create_index("ix_financial_transactions_scenario_tag", "financial_transactions", ["scenario_tag"])

    op.create_table(
        "liquidity_positions",
        sa.Column("position_id", sa.String(length=128), primary_key=True),
        sa.Column(
            "entity_id",
            sa.String(length=128),
            sa.ForeignKey("entities.entity_id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "account_id",
            sa.String(length=128),
            sa.ForeignKey("bank_accounts.account_id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "run_id",
            sa.String(length=128),
            sa.ForeignKey("analysis_runs.run_id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("as_of_date", sa.Date(), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False, server_default="USD"),
        sa.Column("opening_balance", sa.Numeric(20, 2), nullable=False),
        sa.Column("total_inflows", sa.Numeric(20, 2), nullable=False),
        sa.Column("total_outflows", sa.Numeric(20, 2), nullable=False),
        sa.Column("net_flow", sa.Numeric(20, 2), nullable=False),
        sa.Column("closing_balance", sa.Numeric(20, 2), nullable=False),
        sa.Column("data_quality_status", sa.String(length=32), nullable=False, server_default="verified"),
        sa.Column("scenario_tag", sa.String(length=64), nullable=True),
        sa.Column("is_synthetic", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_liq_pos_entity_date", "liquidity_positions", ["entity_id", "as_of_date"])
    op.create_index("ix_liq_pos_run_id", "liquidity_positions", ["run_id"])
    op.create_index("ix_liquidity_positions_scenario_tag", "liquidity_positions", ["scenario_tag"])

    op.create_table(
        "model_versions",
        sa.Column("model_version_id", sa.String(length=128), primary_key=True),
        sa.Column("model_name", sa.String(length=128), nullable=False),
        sa.Column("model_type", sa.String(length=64), nullable=False),
        sa.Column("version_tag", sa.String(length=64), nullable=False),
        sa.Column("algorithm", sa.String(length=128), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("metrics_json", JSONB_TYPE, nullable=False),
        sa.Column("metadata_json", JSONB_TYPE, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("model_name", "version_tag", name="uq_model_versions_name_tag"),
    )
    op.create_index("ix_model_versions_model_name", "model_versions", ["model_name"])

    op.create_table(
        "forecast_results",
        sa.Column("forecast_id", sa.String(length=128), primary_key=True),
        sa.Column(
            "run_id",
            sa.String(length=128),
            sa.ForeignKey("analysis_runs.run_id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "entity_id",
            sa.String(length=128),
            sa.ForeignKey("entities.entity_id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "model_version_id",
            sa.String(length=128),
            sa.ForeignKey("model_versions.model_version_id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("forecast_date", sa.Date(), nullable=False),
        sa.Column("horizon_day", sa.Integer(), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False, server_default="USD"),
        sa.Column("predicted_inflows", sa.Numeric(20, 2), nullable=False),
        sa.Column("predicted_outflows", sa.Numeric(20, 2), nullable=False),
        sa.Column("predicted_balance", sa.Numeric(20, 2), nullable=False),
        sa.Column("predicted_liquidity_gap", sa.Numeric(20, 2), nullable=False, server_default="0.00"),
        sa.Column("metadata_json", JSONB_TYPE, nullable=False),
        sa.Column("is_synthetic", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_forecast_run_date", "forecast_results", ["run_id", "forecast_date"])
    op.create_index("ix_forecast_entity_date", "forecast_results", ["entity_id", "forecast_date"])

    op.create_table(
        "anomaly_records",
        sa.Column("anomaly_id", sa.String(length=128), primary_key=True),
        sa.Column(
            "run_id",
            sa.String(length=128),
            sa.ForeignKey("analysis_runs.run_id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "entity_id",
            sa.String(length=128),
            sa.ForeignKey("entities.entity_id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "account_id",
            sa.String(length=128),
            sa.ForeignKey("bank_accounts.account_id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "model_version_id",
            sa.String(length=128),
            sa.ForeignKey("model_versions.model_version_id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("detected_date", sa.Date(), nullable=False),
        sa.Column("anomaly_type", sa.String(length=64), nullable=False),
        sa.Column("severity", sa.String(length=32), nullable=False),
        sa.Column("score", sa.Numeric(12, 6), nullable=True),
        sa.Column("observed_amount", sa.Numeric(20, 2), nullable=True),
        sa.Column("currency", sa.String(length=3), nullable=False, server_default="USD"),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("metadata_json", JSONB_TYPE, nullable=False),
        sa.Column("is_synthetic", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_anomaly_run_severity", "anomaly_records", ["run_id", "severity"])
    op.create_index("ix_anomaly_entity_date", "anomaly_records", ["entity_id", "detected_date"])

    op.create_table(
        "stress_assessments",
        sa.Column("assessment_id", sa.String(length=128), primary_key=True),
        sa.Column(
            "run_id",
            sa.String(length=128),
            sa.ForeignKey("analysis_runs.run_id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "entity_id",
            sa.String(length=128),
            sa.ForeignKey("entities.entity_id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("currency", sa.String(length=3), nullable=False, server_default="USD"),
        sa.Column("projected_closing_balance", sa.Numeric(20, 2), nullable=False),
        sa.Column("stress_outflow", sa.Numeric(20, 2), nullable=False),
        sa.Column("minimum_buffer", sa.Numeric(20, 2), nullable=False),
        sa.Column("moderate_buffer", sa.Numeric(20, 2), nullable=False),
        sa.Column("stressed_balance", sa.Numeric(20, 2), nullable=False),
        sa.Column("shortfall", sa.Numeric(20, 2), nullable=False),
        sa.Column("risk_level", sa.String(length=32), nullable=False),
        sa.Column("trigger_wf3", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("explanation", sa.Text(), nullable=True),
        sa.Column("metadata_json", JSONB_TYPE, nullable=False),
        sa.Column("is_synthetic", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_stress_run_level", "stress_assessments", ["run_id", "risk_level"])
    op.create_index("ix_stress_entity_created", "stress_assessments", ["entity_id", "created_at"])

    op.create_table(
        "funding_sources",
        sa.Column("source_id", sa.String(length=128), primary_key=True),
        sa.Column(
            "entity_id",
            sa.String(length=128),
            sa.ForeignKey("entities.entity_id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("source_name", sa.String(length=255), nullable=False),
        sa.Column("source_type", sa.String(length=64), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False, server_default="USD"),
        sa.Column("capacity", sa.Numeric(20, 2), nullable=False),
        sa.Column("min_draw_amount", sa.Numeric(20, 2), nullable=False, server_default="0.00"),
        sa.Column("unit_cost", sa.Numeric(12, 6), nullable=False),
        sa.Column("maturity_days", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("settlement_lag_days", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("counterparty", sa.String(length=255), nullable=True),
        sa.Column("counterparty_limit", sa.Numeric(20, 2), nullable=True),
        sa.Column("requires_collateral", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("is_available", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("is_synthetic", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_funding_sources_entity_avail", "funding_sources", ["entity_id", "is_available"])

    op.create_table(
        "collateral_records",
        sa.Column("collateral_id", sa.String(length=128), primary_key=True),
        sa.Column(
            "entity_id",
            sa.String(length=128),
            sa.ForeignKey("entities.entity_id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "source_id",
            sa.String(length=128),
            sa.ForeignKey("funding_sources.source_id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("asset_code", sa.String(length=64), nullable=False),
        sa.Column("asset_type", sa.String(length=64), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False, server_default="USD"),
        sa.Column("market_value", sa.Numeric(20, 2), nullable=False),
        sa.Column("haircut_pct", sa.Numeric(8, 4), nullable=False, server_default="0.0000"),
        sa.Column("eligible_value", sa.Numeric(20, 2), nullable=False),
        sa.Column("is_eligible", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("is_synthetic", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_collateral_entity_eligible", "collateral_records", ["entity_id", "is_eligible"])

    op.create_table(
        "funding_strategies",
        sa.Column("strategy_id", sa.String(length=128), primary_key=True),
        sa.Column(
            "run_id",
            sa.String(length=128),
            sa.ForeignKey("analysis_runs.run_id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "entity_id",
            sa.String(length=128),
            sa.ForeignKey("entities.entity_id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("currency", sa.String(length=3), nullable=False, server_default="USD"),
        sa.Column("solver_method", sa.String(length=64), nullable=False, server_default="greedy_baseline"),
        sa.Column("required_funding", sa.Numeric(20, 2), nullable=False),
        sa.Column("unmet_requirement", sa.Numeric(20, 2), nullable=False),
        sa.Column("total_estimated_cost", sa.Numeric(20, 2), nullable=False),
        sa.Column("allocations_json", JSONB_TYPE, nullable=False),
        sa.Column("collateral_status", sa.String(length=32), nullable=False, server_default="not_evaluated"),
        sa.Column("feasible", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("escalation_required", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("approval_required", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("simulation_only", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("warnings_json", JSONB_TYPE, nullable=False),
        sa.Column("is_synthetic", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_funding_strat_run_id", "funding_strategies", ["run_id"])
    op.create_index("ix_funding_strat_entity", "funding_strategies", ["entity_id", "created_at"])

    op.create_table(
        "approval_requests",
        sa.Column("approval_id", sa.String(length=128), primary_key=True),
        sa.Column(
            "run_id",
            sa.String(length=128),
            sa.ForeignKey("analysis_runs.run_id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "entity_id",
            sa.String(length=128),
            sa.ForeignKey("entities.entity_id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "strategy_id",
            sa.String(length=128),
            sa.ForeignKey("funding_strategies.strategy_id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="pending"),
        sa.Column("approval_ref", sa.String(length=128), nullable=True, unique=True),
        sa.Column("requested_by", sa.String(length=128), nullable=False, server_default="system"),
        sa.Column("decided_by", sa.String(length=128), nullable=True),
        sa.Column("decision_notes", sa.Text(), nullable=True),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("is_synthetic", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_approval_status", "approval_requests", ["status"])
    op.create_index("ix_approval_run_id", "approval_requests", ["run_id"])

    op.create_table(
        "treasury_actions",
        sa.Column("action_id", sa.String(length=128), primary_key=True),
        sa.Column(
            "run_id",
            sa.String(length=128),
            sa.ForeignKey("analysis_runs.run_id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "entity_id",
            sa.String(length=128),
            sa.ForeignKey("entities.entity_id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "strategy_id",
            sa.String(length=128),
            sa.ForeignKey("funding_strategies.strategy_id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "approval_id",
            sa.String(length=128),
            sa.ForeignKey("approval_requests.approval_id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("action_type", sa.String(length=64), nullable=False),
        sa.Column("total_amount", sa.Numeric(20, 2), nullable=False, server_default="0.00"),
        sa.Column("currency", sa.String(length=3), nullable=False, server_default="USD"),
        sa.Column(
            "simulation_status", sa.String(length=32), nullable=False, server_default="pending_approval"
        ),
        sa.Column("simulation_only", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column(
            "live_execution_permitted", sa.Boolean(), nullable=False, server_default=sa.text("false")
        ),
        sa.Column("actions_json", JSONB_TYPE, nullable=False),
        sa.Column("is_synthetic", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_treasury_actions_run_id", "treasury_actions", ["run_id"])
    op.create_index("ix_treasury_actions_status", "treasury_actions", ["simulation_status"])


def downgrade() -> None:
    op.drop_table("treasury_actions")
    op.drop_table("approval_requests")
    op.drop_table("funding_strategies")
    op.drop_table("collateral_records")
    op.drop_table("funding_sources")
    op.drop_table("stress_assessments")
    op.drop_table("anomaly_records")
    op.drop_table("forecast_results")
    op.drop_table("model_versions")
    op.drop_table("liquidity_positions")
    op.drop_table("financial_transactions")
    op.drop_table("bank_accounts")
    op.drop_column("entities", "updated_at")
    op.drop_column("entities", "country_code")
    op.drop_column("entities", "entity_type")

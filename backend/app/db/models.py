from __future__ import annotations

from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Any
from uuid import uuid4

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

# Use JSONB on PostgreSQL and standard JSON on SQLite (for isolated unit tests).
FlexibleJSON = JSON().with_variant(JSONB(), "postgresql")


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _new_id(prefix: str) -> str:
    return f"{prefix}-{uuid4().hex[:12].upper()}"


# ---------------------------------------------------------------------------
# 1. entities (reused & extended from Milestone 1)
# ---------------------------------------------------------------------------
class Entity(Base):
    """Legal/treasury banking entity tracked in LiquidityOS."""

    __tablename__ = "entities"

    entity_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    base_currency: Mapped[str] = mapped_column(String(3), nullable=False, default="USD")
    entity_type: Mapped[str] = mapped_column(String(64), nullable=False, default="synthetic_bank")
    country_code: Mapped[str] = mapped_column(String(2), nullable=False, default="US")
    is_synthetic: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False
    )

    bank_accounts: Mapped[list[BankAccount]] = relationship(back_populates="entity")
    analysis_runs: Mapped[list[AnalysisRun]] = relationship(back_populates="entity")
    funding_sources: Mapped[list[FundingSource]] = relationship(back_populates="entity")
    collateral_records: Mapped[list[CollateralRecord]] = relationship(back_populates="entity")


# ---------------------------------------------------------------------------
# 2. bank_accounts
# ---------------------------------------------------------------------------
class BankAccount(Base):
    """Treasury bank/nostro/reserve account belonging to an entity."""

    __tablename__ = "bank_accounts"
    __table_args__ = (
        UniqueConstraint("entity_id", "account_number", name="uq_bank_accounts_entity_number"),
        Index("ix_bank_accounts_entity_currency", "entity_id", "currency"),
    )

    account_id: Mapped[str] = mapped_column(String(128), primary_key=True, default=lambda: _new_id("ACC"))
    entity_id: Mapped[str] = mapped_column(
        String(128), ForeignKey("entities.entity_id", ondelete="RESTRICT"), nullable=False, index=True
    )
    account_number: Mapped[str] = mapped_column(String(64), nullable=False)
    account_name: Mapped[str] = mapped_column(String(255), nullable=False)
    account_type: Mapped[str] = mapped_column(String(64), nullable=False, default="nostro")
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="USD")
    opening_balance: Mapped[Decimal] = mapped_column(Numeric(20, 2), nullable=False, default=Decimal("0.00"))
    current_balance: Mapped[Decimal] = mapped_column(Numeric(20, 2), nullable=False, default=Decimal("0.00"))
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="active")
    is_synthetic: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)

    entity: Mapped[Entity] = relationship(back_populates="bank_accounts")
    transactions: Mapped[list[FinancialTransaction]] = relationship(back_populates="bank_account")


# ---------------------------------------------------------------------------
# 3. financial_transactions
# ---------------------------------------------------------------------------
class FinancialTransaction(Base):
    """Historical or expected cash-flow transaction record."""

    __tablename__ = "financial_transactions"
    __table_args__ = (
        Index("ix_fin_tx_entity_date", "entity_id", "value_date"),
        Index("ix_fin_tx_account_date", "account_id", "value_date"),
        Index("ix_fin_tx_direction_status", "direction", "settlement_status"),
    )

    transaction_id: Mapped[str] = mapped_column(
        String(128), primary_key=True, default=lambda: _new_id("TXN")
    )
    entity_id: Mapped[str] = mapped_column(
        String(128), ForeignKey("entities.entity_id", ondelete="RESTRICT"), nullable=False, index=True
    )
    account_id: Mapped[str] = mapped_column(
        String(128), ForeignKey("bank_accounts.account_id", ondelete="RESTRICT"), nullable=False, index=True
    )
    direction: Mapped[str] = mapped_column(String(16), nullable=False)  # inflow | outflow
    amount: Mapped[Decimal] = mapped_column(Numeric(20, 2), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="USD")
    category: Mapped[str] = mapped_column(String(64), nullable=False)
    counterparty: Mapped[str | None] = mapped_column(String(255), nullable=True)
    value_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    settlement_status: Mapped[str] = mapped_column(String(32), nullable=False, default="settled")
    is_expected: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_anomaly_injected: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    scenario_tag: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(FlexibleJSON, nullable=False, default=dict)
    is_synthetic: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)

    bank_account: Mapped[BankAccount] = relationship(back_populates="transactions")


# ---------------------------------------------------------------------------
# 4. liquidity_positions
# ---------------------------------------------------------------------------
class LiquidityPosition(Base):
    """Historical or reconstructed daily liquidity position snapshot."""

    __tablename__ = "liquidity_positions"
    __table_args__ = (
        Index("ix_liq_pos_entity_date", "entity_id", "as_of_date"),
        Index("ix_liq_pos_run_id", "run_id"),
    )

    position_id: Mapped[str] = mapped_column(
        String(128), primary_key=True, default=lambda: _new_id("POS")
    )
    entity_id: Mapped[str] = mapped_column(
        String(128), ForeignKey("entities.entity_id", ondelete="RESTRICT"), nullable=False, index=True
    )
    account_id: Mapped[str | None] = mapped_column(
        String(128), ForeignKey("bank_accounts.account_id", ondelete="SET NULL"), nullable=True
    )
    run_id: Mapped[str | None] = mapped_column(
        String(128), ForeignKey("analysis_runs.run_id", ondelete="SET NULL"), nullable=True
    )
    as_of_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="USD")
    opening_balance: Mapped[Decimal] = mapped_column(Numeric(20, 2), nullable=False)
    total_inflows: Mapped[Decimal] = mapped_column(Numeric(20, 2), nullable=False)
    total_outflows: Mapped[Decimal] = mapped_column(Numeric(20, 2), nullable=False)
    net_flow: Mapped[Decimal] = mapped_column(Numeric(20, 2), nullable=False)
    closing_balance: Mapped[Decimal] = mapped_column(Numeric(20, 2), nullable=False)
    data_quality_status: Mapped[str] = mapped_column(String(32), nullable=False, default="verified")
    scenario_tag: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    is_synthetic: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)


# ---------------------------------------------------------------------------
# 5. analysis_runs (reused & preserved from Milestone 1)
# ---------------------------------------------------------------------------
class AnalysisRun(Base):
    """Top-level liquidity analysis run sharing one run_id across WF1–WF4."""

    __tablename__ = "analysis_runs"

    run_id: Mapped[str] = mapped_column(String(128), primary_key=True, default=lambda: _new_id("RUN"))
    entity_id: Mapped[str] = mapped_column(
        String(128), ForeignKey("entities.entity_id", ondelete="RESTRICT"), nullable=False, index=True
    )
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="created", index=True)
    orchestration_mode: Mapped[str] = mapped_column(String(32), nullable=False, default="backend")
    scenario: Mapped[str | None] = mapped_column(String(128), nullable=True)
    is_synthetic: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    idempotency_key: Mapped[str | None] = mapped_column(String(128), nullable=True, unique=True)
    input_payload: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False
    )

    entity: Mapped[Entity] = relationship(back_populates="analysis_runs")
    workflow_executions: Mapped[list[WorkflowExecution]] = relationship(
        back_populates="analysis_run", cascade="all, delete-orphan"
    )
    audit_logs: Mapped[list[AuditLog]] = relationship(back_populates="analysis_run")


# ---------------------------------------------------------------------------
# 6. workflow_executions (reused & preserved from Milestone 1)
# ---------------------------------------------------------------------------
class WorkflowExecution(Base):
    """Tracks each external AgentiQX workflow invocation linked to an analysis run."""

    __tablename__ = "workflow_executions"
    __table_args__ = (
        UniqueConstraint("idempotency_key", name="uq_workflow_executions_idempotency_key"),
        Index("ix_workflow_executions_run_wf", "run_id", "workflow_key"),
    )

    execution_id: Mapped[str] = mapped_column(
        String(128), primary_key=True, default=lambda: _new_id("EXEC")
    )
    run_id: Mapped[str] = mapped_column(
        String(128),
        ForeignKey("analysis_runs.run_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    workflow_key: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    flow_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    invoke_url_configured: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    external_execution_id: Mapped[str | None] = mapped_column(String(255), nullable=True, index=True)
    idempotency_key: Mapped[str | None] = mapped_column(String(128), nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending", index=True)
    http_status_code: Mapped[int | None] = mapped_column(Integer, nullable=True)
    request_payload: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    result_payload: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    warnings: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    errors: Mapped[list[dict[str, Any]]] = mapped_column(JSON, nullable=False, default=list)
    execution_metadata: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False
    )

    analysis_run: Mapped[AnalysisRun] = relationship(back_populates="workflow_executions")


# ---------------------------------------------------------------------------
# 7. model_versions
# ---------------------------------------------------------------------------
class ModelVersion(Base):
    """Registry of forecasting, anomaly detection, and optimisation model versions."""

    __tablename__ = "model_versions"
    __table_args__ = (
        UniqueConstraint("model_name", "version_tag", name="uq_model_versions_name_tag"),
    )

    model_version_id: Mapped[str] = mapped_column(
        String(128), primary_key=True, default=lambda: _new_id("MOD")
    )
    model_name: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    model_type: Mapped[str] = mapped_column(String(64), nullable=False)
    version_tag: Mapped[str] = mapped_column(String(64), nullable=False)
    algorithm: Mapped[str] = mapped_column(String(128), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    metrics_json: Mapped[dict[str, Any]] = mapped_column(FlexibleJSON, nullable=False, default=dict)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(FlexibleJSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)


# ---------------------------------------------------------------------------
# 8. forecast_results
# ---------------------------------------------------------------------------
class ForecastResult(Base):
    """Predicted inflows, outflows, balances, and liquidity gaps per horizon date."""

    __tablename__ = "forecast_results"
    __table_args__ = (
        Index("ix_forecast_run_date", "run_id", "forecast_date"),
        Index("ix_forecast_entity_date", "entity_id", "forecast_date"),
    )

    forecast_id: Mapped[str] = mapped_column(
        String(128), primary_key=True, default=lambda: _new_id("FCT")
    )
    run_id: Mapped[str] = mapped_column(
        String(128), ForeignKey("analysis_runs.run_id", ondelete="CASCADE"), nullable=False, index=True
    )
    entity_id: Mapped[str] = mapped_column(
        String(128), ForeignKey("entities.entity_id", ondelete="RESTRICT"), nullable=False, index=True
    )
    model_version_id: Mapped[str | None] = mapped_column(
        String(128), ForeignKey("model_versions.model_version_id", ondelete="SET NULL"), nullable=True
    )
    forecast_date: Mapped[date] = mapped_column(Date, nullable=False)
    horizon_day: Mapped[int] = mapped_column(Integer, nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="USD")
    predicted_inflows: Mapped[Decimal] = mapped_column(Numeric(20, 2), nullable=False)
    predicted_outflows: Mapped[Decimal] = mapped_column(Numeric(20, 2), nullable=False)
    predicted_balance: Mapped[Decimal] = mapped_column(Numeric(20, 2), nullable=False)
    predicted_liquidity_gap: Mapped[Decimal] = mapped_column(
        Numeric(20, 2), nullable=False, default=Decimal("0.00")
    )
    metadata_json: Mapped[dict[str, Any]] = mapped_column(FlexibleJSON, nullable=False, default=dict)
    is_synthetic: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)


# ---------------------------------------------------------------------------
# 9. anomaly_records
# ---------------------------------------------------------------------------
class AnomalyRecord(Base):
    """Detected abnormal liquidity movements or transaction spikes."""

    __tablename__ = "anomaly_records"
    __table_args__ = (
        Index("ix_anomaly_run_severity", "run_id", "severity"),
        Index("ix_anomaly_entity_date", "entity_id", "detected_date"),
    )

    anomaly_id: Mapped[str] = mapped_column(
        String(128), primary_key=True, default=lambda: _new_id("ANM")
    )
    run_id: Mapped[str] = mapped_column(
        String(128), ForeignKey("analysis_runs.run_id", ondelete="CASCADE"), nullable=False, index=True
    )
    entity_id: Mapped[str] = mapped_column(
        String(128), ForeignKey("entities.entity_id", ondelete="RESTRICT"), nullable=False, index=True
    )
    account_id: Mapped[str | None] = mapped_column(
        String(128), ForeignKey("bank_accounts.account_id", ondelete="SET NULL"), nullable=True
    )
    model_version_id: Mapped[str | None] = mapped_column(
        String(128), ForeignKey("model_versions.model_version_id", ondelete="SET NULL"), nullable=True
    )
    detected_date: Mapped[date] = mapped_column(Date, nullable=False)
    anomaly_type: Mapped[str] = mapped_column(String(64), nullable=False)
    severity: Mapped[str] = mapped_column(String(32), nullable=False)
    score: Mapped[Decimal | None] = mapped_column(Numeric(12, 6), nullable=True)
    observed_amount: Mapped[Decimal | None] = mapped_column(Numeric(20, 2), nullable=True)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="USD")
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(FlexibleJSON, nullable=False, default=dict)
    is_synthetic: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)


# ---------------------------------------------------------------------------
# 10. stress_assessments
# ---------------------------------------------------------------------------
class StressAssessment(Base):
    """WF2 liquidity stress evaluation record."""

    __tablename__ = "stress_assessments"
    __table_args__ = (
        Index("ix_stress_run_level", "run_id", "risk_level"),
        Index("ix_stress_entity_created", "entity_id", "created_at"),
    )

    assessment_id: Mapped[str] = mapped_column(
        String(128), primary_key=True, default=lambda: _new_id("STR")
    )
    run_id: Mapped[str] = mapped_column(
        String(128), ForeignKey("analysis_runs.run_id", ondelete="CASCADE"), nullable=False, index=True
    )
    entity_id: Mapped[str] = mapped_column(
        String(128), ForeignKey("entities.entity_id", ondelete="RESTRICT"), nullable=False, index=True
    )
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="USD")
    projected_closing_balance: Mapped[Decimal] = mapped_column(Numeric(20, 2), nullable=False)
    stress_outflow: Mapped[Decimal] = mapped_column(Numeric(20, 2), nullable=False)
    minimum_buffer: Mapped[Decimal] = mapped_column(Numeric(20, 2), nullable=False)
    moderate_buffer: Mapped[Decimal] = mapped_column(Numeric(20, 2), nullable=False)
    stressed_balance: Mapped[Decimal] = mapped_column(Numeric(20, 2), nullable=False)
    shortfall: Mapped[Decimal] = mapped_column(Numeric(20, 2), nullable=False)
    risk_level: Mapped[str] = mapped_column(String(32), nullable=False)
    trigger_wf3: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    explanation: Mapped[str | None] = mapped_column(Text, nullable=True)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(FlexibleJSON, nullable=False, default=dict)
    is_synthetic: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)


# ---------------------------------------------------------------------------
# 11. funding_sources
# ---------------------------------------------------------------------------
class FundingSource(Base):
    """Eligible treasury funding source with capacity, cost, and constraints."""

    __tablename__ = "funding_sources"
    __table_args__ = (
        Index("ix_funding_sources_entity_avail", "entity_id", "is_available"),
    )

    source_id: Mapped[str] = mapped_column(String(128), primary_key=True, default=lambda: _new_id("SRC"))
    entity_id: Mapped[str] = mapped_column(
        String(128), ForeignKey("entities.entity_id", ondelete="RESTRICT"), nullable=False, index=True
    )
    source_name: Mapped[str] = mapped_column(String(255), nullable=False)
    source_type: Mapped[str] = mapped_column(String(64), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="USD")
    capacity: Mapped[Decimal] = mapped_column(Numeric(20, 2), nullable=False)
    min_draw_amount: Mapped[Decimal] = mapped_column(
        Numeric(20, 2), nullable=False, default=Decimal("0.00")
    )
    unit_cost: Mapped[Decimal] = mapped_column(Numeric(12, 6), nullable=False)
    maturity_days: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    settlement_lag_days: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    counterparty: Mapped[str | None] = mapped_column(String(255), nullable=True)
    counterparty_limit: Mapped[Decimal | None] = mapped_column(Numeric(20, 2), nullable=True)
    requires_collateral: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_available: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    is_synthetic: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)

    entity: Mapped[Entity] = relationship(back_populates="funding_sources")
    collateral_records: Mapped[list[CollateralRecord]] = relationship(back_populates="funding_source")


# ---------------------------------------------------------------------------
# 12. collateral_records
# ---------------------------------------------------------------------------
class CollateralRecord(Base):
    """Collateral pool assets and haircuts associated with entities/sources."""

    __tablename__ = "collateral_records"
    __table_args__ = (
        Index("ix_collateral_entity_eligible", "entity_id", "is_eligible"),
    )

    collateral_id: Mapped[str] = mapped_column(
        String(128), primary_key=True, default=lambda: _new_id("COL")
    )
    entity_id: Mapped[str] = mapped_column(
        String(128), ForeignKey("entities.entity_id", ondelete="RESTRICT"), nullable=False, index=True
    )
    source_id: Mapped[str | None] = mapped_column(
        String(128), ForeignKey("funding_sources.source_id", ondelete="SET NULL"), nullable=True
    )
    asset_code: Mapped[str] = mapped_column(String(64), nullable=False)
    asset_type: Mapped[str] = mapped_column(String(64), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="USD")
    market_value: Mapped[Decimal] = mapped_column(Numeric(20, 2), nullable=False)
    haircut_pct: Mapped[Decimal] = mapped_column(Numeric(8, 4), nullable=False, default=Decimal("0.0000"))
    eligible_value: Mapped[Decimal] = mapped_column(Numeric(20, 2), nullable=False)
    is_eligible: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    is_synthetic: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)

    entity: Mapped[Entity] = relationship(back_populates="collateral_records")
    funding_source: Mapped[FundingSource | None] = relationship(back_populates="collateral_records")


# ---------------------------------------------------------------------------
# 13. funding_strategies
# ---------------------------------------------------------------------------
class FundingStrategy(Base):
    """WF3 funding optimisation output (greedy baseline or LP/MILP)."""

    __tablename__ = "funding_strategies"
    __table_args__ = (
        Index("ix_funding_strat_run_id", "run_id"),
        Index("ix_funding_strat_entity", "entity_id", "created_at"),
    )

    strategy_id: Mapped[str] = mapped_column(
        String(128), primary_key=True, default=lambda: _new_id("STG")
    )
    run_id: Mapped[str] = mapped_column(
        String(128), ForeignKey("analysis_runs.run_id", ondelete="CASCADE"), nullable=False
    )
    entity_id: Mapped[str] = mapped_column(
        String(128), ForeignKey("entities.entity_id", ondelete="RESTRICT"), nullable=False
    )
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="USD")
    solver_method: Mapped[str] = mapped_column(String(64), nullable=False, default="greedy_baseline")
    required_funding: Mapped[Decimal] = mapped_column(Numeric(20, 2), nullable=False)
    unmet_requirement: Mapped[Decimal] = mapped_column(Numeric(20, 2), nullable=False)
    total_estimated_cost: Mapped[Decimal] = mapped_column(Numeric(20, 2), nullable=False)
    allocations_json: Mapped[list[dict[str, Any]]] = mapped_column(
        FlexibleJSON, nullable=False, default=list
    )
    collateral_status: Mapped[str] = mapped_column(String(32), nullable=False, default="not_evaluated")
    feasible: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    escalation_required: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    approval_required: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    simulation_only: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    warnings_json: Mapped[list[str]] = mapped_column(FlexibleJSON, nullable=False, default=list)
    is_synthetic: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)


# ---------------------------------------------------------------------------
# 14. approval_requests
# ---------------------------------------------------------------------------
class ApprovalRequest(Base):
    """Human approval workflow record governing WF4 simulated actions."""

    __tablename__ = "approval_requests"
    __table_args__ = (
        Index("ix_approval_status", "status"),
        Index("ix_approval_run_id", "run_id"),
    )

    approval_id: Mapped[str] = mapped_column(
        String(128), primary_key=True, default=lambda: _new_id("APR")
    )
    run_id: Mapped[str] = mapped_column(
        String(128), ForeignKey("analysis_runs.run_id", ondelete="CASCADE"), nullable=False
    )
    entity_id: Mapped[str] = mapped_column(
        String(128), ForeignKey("entities.entity_id", ondelete="RESTRICT"), nullable=False, index=True
    )
    strategy_id: Mapped[str | None] = mapped_column(
        String(128), ForeignKey("funding_strategies.strategy_id", ondelete="SET NULL"), nullable=True
    )
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending")
    approval_ref: Mapped[str | None] = mapped_column(String(128), nullable=True, unique=True)
    requested_by: Mapped[str] = mapped_column(String(128), nullable=False, default="system")
    decided_by: Mapped[str | None] = mapped_column(String(128), nullable=True)
    decision_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    is_synthetic: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)


# ---------------------------------------------------------------------------
# 15. treasury_actions
# ---------------------------------------------------------------------------
class TreasuryAction(Base):
    """Simulation-only treasury action coordinated by WF4."""

    __tablename__ = "treasury_actions"
    __table_args__ = (
        Index("ix_treasury_actions_run_id", "run_id"),
        Index("ix_treasury_actions_status", "simulation_status"),
    )

    action_id: Mapped[str] = mapped_column(
        String(128), primary_key=True, default=lambda: _new_id("ACT")
    )
    run_id: Mapped[str] = mapped_column(
        String(128), ForeignKey("analysis_runs.run_id", ondelete="CASCADE"), nullable=False
    )
    entity_id: Mapped[str] = mapped_column(
        String(128), ForeignKey("entities.entity_id", ondelete="RESTRICT"), nullable=False, index=True
    )
    strategy_id: Mapped[str | None] = mapped_column(
        String(128), ForeignKey("funding_strategies.strategy_id", ondelete="SET NULL"), nullable=True
    )
    approval_id: Mapped[str | None] = mapped_column(
        String(128), ForeignKey("approval_requests.approval_id", ondelete="SET NULL"), nullable=True
    )
    action_type: Mapped[str] = mapped_column(String(64), nullable=False)
    total_amount: Mapped[Decimal] = mapped_column(Numeric(20, 2), nullable=False, default=Decimal("0.00"))
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="USD")
    simulation_status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending_approval")
    simulation_only: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    live_execution_permitted: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    actions_json: Mapped[list[dict[str, Any]]] = mapped_column(
        FlexibleJSON, nullable=False, default=list
    )
    is_synthetic: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)


# ---------------------------------------------------------------------------
# 16. audit_logs (reused & preserved from Milestone 1)
# ---------------------------------------------------------------------------
class AuditLog(Base):
    """Immutable audit trail for workflow transitions, agent events, and approvals."""

    __tablename__ = "audit_logs"

    audit_id: Mapped[str] = mapped_column(String(128), primary_key=True, default=lambda: _new_id("AUD"))
    run_id: Mapped[str | None] = mapped_column(
        String(128),
        ForeignKey("analysis_runs.run_id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    workflow_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    action_id: Mapped[str | None] = mapped_column(String(128), nullable=True, index=True)
    approval_reference: Mapped[str | None] = mapped_column(String(128), nullable=True)
    event_type: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    actor: Mapped[str] = mapped_column(String(128), nullable=False, default="system")
    previous_state: Mapped[str | None] = mapped_column(String(64), nullable=True)
    new_state: Mapped[str | None] = mapped_column(String(64), nullable=True)
    details: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, nullable=False, index=True
    )

    analysis_run: Mapped[AnalysisRun | None] = relationship(back_populates="audit_logs")

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class EntityCreateRequest(BaseModel):
    entity_id: str = Field(..., min_length=1, max_length=128)
    name: str = Field(..., min_length=1, max_length=255)
    base_currency: str = Field(default="USD", min_length=3, max_length=3)
    entity_type: str = Field(default="synthetic_bank", max_length=64)
    country_code: str = Field(default="US", min_length=2, max_length=2)
    is_synthetic: bool = True


class EntityResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    entity_id: str
    name: str
    base_currency: str
    entity_type: str
    country_code: str
    is_synthetic: bool
    created_at: datetime
    updated_at: datetime


class BankAccountResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    account_id: str
    entity_id: str
    account_number: str
    account_name: str
    account_type: str
    currency: str
    opening_balance: Decimal
    current_balance: Decimal
    status: str
    is_synthetic: bool


class FinancialTransactionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    transaction_id: str
    entity_id: str
    account_id: str
    direction: str
    amount: Decimal
    currency: str
    category: str
    counterparty: str | None = None
    value_date: date
    settlement_status: str
    is_expected: bool
    is_anomaly_injected: bool
    scenario_tag: str | None = None
    is_synthetic: bool


class LiquidityPositionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    position_id: str
    entity_id: str
    account_id: str | None = None
    run_id: str | None = None
    as_of_date: date
    currency: str
    opening_balance: Decimal
    total_inflows: Decimal
    total_outflows: Decimal
    net_flow: Decimal
    closing_balance: Decimal
    data_quality_status: str
    scenario_tag: str | None = None
    is_synthetic: bool


class FundingSourceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    source_id: str
    entity_id: str
    source_name: str
    source_type: str
    currency: str
    capacity: Decimal
    min_draw_amount: Decimal
    unit_cost: Decimal
    maturity_days: int
    settlement_lag_days: int
    counterparty: str | None = None
    counterparty_limit: Decimal | None = None
    requires_collateral: bool
    is_available: bool
    is_synthetic: bool


class CollateralRecordResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    collateral_id: str
    entity_id: str
    source_id: str | None = None
    asset_code: str
    asset_type: str
    currency: str
    market_value: Decimal
    haircut_pct: Decimal
    eligible_value: Decimal
    is_eligible: bool
    is_synthetic: bool


class ForecastResultResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    forecast_id: str
    run_id: str
    entity_id: str
    model_version_id: str | None = None
    forecast_date: date
    horizon_day: int
    currency: str
    predicted_inflows: Decimal
    predicted_outflows: Decimal
    predicted_balance: Decimal
    predicted_liquidity_gap: Decimal
    is_synthetic: bool


class StressAssessmentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    assessment_id: str
    run_id: str
    entity_id: str
    currency: str
    projected_closing_balance: Decimal
    stress_outflow: Decimal
    minimum_buffer: Decimal
    moderate_buffer: Decimal
    stressed_balance: Decimal
    shortfall: Decimal
    risk_level: str
    trigger_wf3: bool
    explanation: str | None = None
    is_synthetic: bool
    created_at: datetime


class FundingStrategyResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    strategy_id: str
    run_id: str
    entity_id: str
    currency: str
    solver_method: str
    required_funding: Decimal
    unmet_requirement: Decimal
    total_estimated_cost: Decimal
    allocations_json: list[dict[str, Any]]
    collateral_status: str
    feasible: bool
    escalation_required: bool
    approval_required: bool
    simulation_only: bool
    warnings_json: list[str]
    is_synthetic: bool
    created_at: datetime


class ApprovalRequestResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    approval_id: str
    run_id: str
    entity_id: str
    strategy_id: str | None = None
    status: str
    approval_ref: str | None = None
    requested_by: str
    decided_by: str | None = None
    decision_notes: str | None = None
    decided_at: datetime | None = None
    is_synthetic: bool
    created_at: datetime


class TreasuryActionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    action_id: str
    run_id: str
    entity_id: str
    strategy_id: str | None = None
    approval_id: str | None = None
    action_type: str
    total_amount: Decimal
    currency: str
    simulation_status: str
    simulation_only: bool
    live_execution_permitted: bool
    actions_json: list[dict[str, Any]]
    is_synthetic: bool
    created_at: datetime

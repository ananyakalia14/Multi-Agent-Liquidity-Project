from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, Field


class ReconciliationRunRequest(BaseModel):
    entity_id: str = Field(..., min_length=1, max_length=128)
    run_id: str | None = Field(default=None, max_length=128)
    as_of_date: date | None = None
    currency: str = Field(default="USD", min_length=3, max_length=3)
    observed_closing_balance: Decimal | None = None
    expected_transactions: list[dict[str, Any]] = Field(
        default_factory=list,
        description="Optional expected obligations to deterministically match against recorded transactions.",
    )
    date_tolerance_days: int = Field(default=1, ge=0, le=7)
    is_synthetic: bool = True


class ReconciliationExceptionItem(BaseModel):
    exception_type: str  # duplicate | unmatched | currency_mismatch | balance_variance | missing_reference | conflicting_record
    severity: str  # info | warning | high
    transaction_id: str | None = None
    account_id: str | None = None
    expected_amount: Decimal | None = None
    observed_amount: Decimal | None = None
    currency: str | None = None
    description: str
    evidence: dict[str, Any] = Field(default_factory=dict)


class DataQualityMetrics(BaseModel):
    total_transactions_evaluated: int
    completeness_ratio: Decimal
    duplicate_count: int
    missing_reference_count: int
    unmatched_transaction_count: int
    currency_inconsistency_count: int
    balance_variance: Decimal | None = None
    reconciliation_completion_status: str
    formula_note: str = (
        "completeness_ratio = (valid_transactions - missing_reference_count) / max(1, total_transactions_evaluated)"
    )


class ReconciliationReportResponse(BaseModel):
    run_id: str
    entity_id: str
    currency: str
    as_of_date: date | None = None
    opening_balance: Decimal
    total_inflows: Decimal
    total_outflows: Decimal
    net_projected_flow: Decimal
    projected_closing_balance: Decimal
    observed_closing_balance: Decimal | None = None
    reconciliation_variance: Decimal | None = None
    matched_transaction_count: int
    probable_match_count: int
    unmatched_transaction_count: int
    duplicate_transaction_count: int
    data_quality_metrics: DataQualityMetrics
    exceptions: list[ReconciliationExceptionItem] = Field(default_factory=list)
    reconciliation_status: str  # reconciled | reconciled_with_warnings | discrepancy_detected
    warnings: list[str] = Field(default_factory=list)
    created_at: datetime

from __future__ import annotations

from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field


class ForecastRunRequest(BaseModel):
    entity_id: str = Field(..., min_length=1, max_length=128)
    run_id: str | None = Field(default=None, max_length=128)
    horizon_days: Literal[1, 3, 7, 14] = 7
    minimum_buffer: Decimal = Field(default=Decimal("80000000.00"), ge=0)
    is_synthetic: bool = True


class AnomalyDetectRequest(BaseModel):
    entity_id: str = Field(..., min_length=1, max_length=128)
    run_id: str | None = Field(default=None, max_length=128)
    contamination: float = Field(default=0.05, gt=0.0, le=0.5)
    random_state: int = 42
    is_synthetic: bool = True


class StressAssessRequest(BaseModel):
    entity_id: str = Field(..., min_length=1, max_length=128)
    run_id: str | None = Field(default=None, max_length=128)
    projected_closing_balance: Decimal
    stress_outflow: Decimal = Field(..., ge=0)
    minimum_buffer: Decimal = Field(..., ge=0)
    moderate_buffer: Decimal = Field(..., ge=0)
    critical_buffer: Decimal | None = Field(default=None, ge=0)
    currency: str = Field(default="USD", min_length=3, max_length=3)
    anomaly_count: int = Field(default=0, ge=0)
    is_synthetic: bool = True

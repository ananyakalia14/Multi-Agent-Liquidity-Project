from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from pydantic import BaseModel, Field


class AgentContextResponse(BaseModel):
    run_id: str
    entity_id: str
    status: str
    orchestration_mode: str
    is_synthetic: bool
    scenario: str | None = None
    input_payload: dict[str, Any] = Field(default_factory=dict)
    completed_workflows: dict[str, dict[str, Any]] = Field(default_factory=dict)


class WorkflowEventCreateRequest(BaseModel):
    run_id: str = Field(..., min_length=1, max_length=128)
    workflow_id: str = Field(..., min_length=1, max_length=64)
    event_type: str = Field(..., min_length=1, max_length=128)
    actor: str = Field(default="agentiqx_agent", max_length=128)
    message: str | None = None
    details: dict[str, Any] = Field(default_factory=dict)


class WorkflowEventResponse(BaseModel):
    event_id: str
    run_id: str
    workflow_id: str
    event_type: str
    recorded_at: datetime


class TreasuryActionSimulateRequest(BaseModel):
    run_id: str = Field(..., min_length=1, max_length=128)
    entity_id: str = Field(..., min_length=1, max_length=128)
    strategy_id: str | None = Field(default=None, max_length=128)
    action_type: str = Field(..., min_length=1, max_length=128)
    summary: str = Field(..., min_length=1, max_length=500)
    parameters: dict[str, Any] = Field(default_factory=dict)


class TreasuryActionSimulateResponse(BaseModel):
    action_id: str
    run_id: str
    entity_id: str
    simulation_only: bool = True
    live_execution_blocked: bool = True
    status: str = "simulated_pending_review"
    recorded_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    warnings: list[str] = Field(default_factory=list)


class FundingSourcesResponse(BaseModel):
    entity_id: str
    data_status: str = "not_seeded_in_milestone_1"
    sources: list[dict[str, Any]] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)

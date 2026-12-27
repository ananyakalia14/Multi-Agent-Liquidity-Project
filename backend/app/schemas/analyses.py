from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.schemas.envelopes import WorkflowKey


class AnalysisCreateRequest(BaseModel):
    entity_id: str = Field(..., min_length=1, max_length=128, examples=["BANK-DEMO-001"])
    scenario: str | None = Field(default="normal", max_length=128)
    is_synthetic: bool = True
    idempotency_key: str | None = Field(default=None, max_length=128)
    trigger_workflow: WorkflowKey | None = Field(
        default=None,
        description=(
            "Optional workflow to invoke immediately. In Milestone 1, defaults to none "
            "unless explicitly provided, or set to 'wf1' / 'integration' once configured."
        ),
    )
    input_payload: dict[str, Any] = Field(default_factory=dict)


class AnalysisStatusResponse(BaseModel):
    run_id: str
    entity_id: str
    status: str
    orchestration_mode: str
    is_synthetic: bool
    scenario: str | None = None
    error_message: str | None = None
    created_at: datetime
    updated_at: datetime


class WorkflowExecutionSummary(BaseModel):
    execution_id: str
    run_id: str
    workflow_key: str
    status: str
    external_execution_id: str | None = None
    invoke_url_configured: bool
    http_status_code: int | None = None
    warnings: list[str] = Field(default_factory=list)
    errors: list[dict[str, Any]] = Field(default_factory=list)
    result_payload: dict[str, Any] | None = None
    started_at: datetime | None = None
    completed_at: datetime | None = None
    created_at: datetime


class AnalysisResultsResponse(BaseModel):
    run_id: str
    entity_id: str
    status: str
    is_synthetic: bool
    orchestration_mode: str
    executions: list[WorkflowExecutionSummary] = Field(default_factory=list)


class WorkflowExecuteRequest(BaseModel):
    run_id: str | None = Field(default=None, max_length=128)
    entity_id: str = Field(default="BANK-DEMO-001", min_length=1, max_length=128)
    event_type: str | None = Field(default=None, max_length=128)
    idempotency_key: str | None = Field(default=None, max_length=128)
    is_synthetic: bool = True
    payload: dict[str, Any] = Field(default_factory=dict)


class WorkflowExecuteResponse(BaseModel):
    execution_id: str
    run_id: str
    workflow_key: WorkflowKey
    status: str
    external_execution_id: str | None = None
    result: dict[str, Any] = Field(default_factory=dict)
    warnings: list[str] = Field(default_factory=list)
    errors: list[dict[str, Any]] = Field(default_factory=list)
    execution_metadata: dict[str, Any] = Field(default_factory=dict)


class AgentiQXWebhookPayload(BaseModel):
    run_id: str = Field(..., min_length=1, max_length=128)
    execution_id: str | None = None
    external_execution_id: str | None = None
    status: Literal["queued", "running", "completed", "failed", "timeout"]
    result: dict[str, Any] = Field(default_factory=dict)
    warnings: list[str] = Field(default_factory=list)
    errors: list[dict[str, Any]] = Field(default_factory=list)
    execution_metadata: dict[str, Any] = Field(default_factory=dict)

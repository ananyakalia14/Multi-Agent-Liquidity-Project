from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Literal

from pydantic import BaseModel, Field

WorkflowKey = Literal["integration", "wf1", "wf2", "wf3", "wf4", "ollama_reference"]


class EnvelopeMetadata(BaseModel):
    source: str = "liquidityos_backend"
    version: str = "1.0"
    idempotency_key: str | None = None
    orchestration_mode: Literal["backend", "integration_foundation"] = "backend"
    callback_url: str | None = None


class WorkflowEnvelope(BaseModel):
    """Standard outbound envelope sent to every AgentiQX workflow."""

    run_id: str = Field(..., min_length=1, max_length=128)
    workflow_id: WorkflowKey
    event_type: str = Field(..., min_length=1, max_length=128)
    entity_id: str = Field(..., min_length=1, max_length=128)
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    payload: dict[str, Any] = Field(default_factory=dict)
    metadata: EnvelopeMetadata = Field(default_factory=EnvelopeMetadata)


class WorkflowErrorDetail(BaseModel):
    code: str
    message: str
    retryable: bool = False
    details: dict[str, Any] = Field(default_factory=dict)


class WorkflowResponseEnvelope(BaseModel):
    """Standard response envelope expected from AgentiQX workflows."""

    run_id: str
    workflow_id: str
    status: Literal[
        "queued",
        "running",
        "completed",
        "failed",
        "timeout",
        "not_configured",
        "unreachable",
        "auth_failed",
        "invalid_schema",
    ]
    result: dict[str, Any] = Field(default_factory=dict)
    warnings: list[str] = Field(default_factory=list)
    errors: list[WorkflowErrorDetail] = Field(default_factory=list)
    execution_metadata: dict[str, Any] = Field(default_factory=dict)

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class AgentContext(BaseModel):
    """Immutable backend-supplied execution context. LLM output can never override it."""

    model_config = ConfigDict(frozen=True)

    user_id: str = Field(..., min_length=1, max_length=128)
    user_role: str = Field(..., min_length=1, max_length=64)
    entity_id: str = Field(..., min_length=1, max_length=128)
    workflow_execution_id: str | None = Field(default=None, max_length=128)
    correlation_id: str | None = Field(default=None, max_length=128)
    metadata: dict[str, Any] = Field(default_factory=dict)

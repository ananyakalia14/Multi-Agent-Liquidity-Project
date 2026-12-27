from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

AgentStatus = Literal["completed", "failed", "iteration_limit_reached", "timeout"]


class AgentResult(BaseModel):
    """Structured output returned by every BaseAgent execution."""

    trace_id: str
    agent_id: str
    run_id: str | None = None
    status: AgentStatus
    final_output: str | None = None
    tool_calls_count: int = Field(default=0, ge=0)
    iterations: int = Field(default=0, ge=0)
    started_at: datetime
    completed_at: datetime
    error_code: str | None = None
    error_message: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)

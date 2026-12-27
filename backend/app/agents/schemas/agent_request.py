from __future__ import annotations

from pydantic import BaseModel, Field

from app.agents.schemas.agent_context import AgentContext


class AgentRequest(BaseModel):
    """Validated input envelope for invoking a registered BaseAgent."""

    agent_id: str = Field(..., min_length=1, max_length=128)
    input: str = Field(..., min_length=1, max_length=16000)
    context: AgentContext
    run_id: str | None = Field(default=None, max_length=128)

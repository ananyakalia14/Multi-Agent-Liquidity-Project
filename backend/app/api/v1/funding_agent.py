from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.agents.definitions.funding_agent import FUNDING_AGENT_ID, create_funding_agent
from app.agents.llm.ollama_provider import OllamaProvider
from app.agents.schemas.agent_context import AgentContext
from app.agents.schemas.agent_request import AgentRequest
from app.agents.schemas.agent_result import AgentResult
from app.core.config import Settings, get_settings
from app.core.jwt_auth import AuthenticatedUser, require_roles
from app.db.session import get_db

router = APIRouter(prefix="/agents/funding", tags=["WF3 Funding Strategy Agent"])


class FundingAgentRunRequest(BaseModel):
    prompt: str = Field(..., min_length=1, max_length=8000)
    entity_id: str = Field(default="BANK-DEMO-001", min_length=1, max_length=128)
    run_id: str | None = Field(default=None, max_length=128)
    allow_optimisation_execution: bool = Field(
        default=False,
        description="Set true ONLY when explicitly requesting persisted MILP funding optimisation.",
    )


@router.post("/run", response_model=AgentResult)
async def run_funding_agent(
    body: FundingAgentRunRequest,
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
    user: Annotated[
        AuthenticatedUser,
        Depends(require_roles("treasury_analyst", "treasury_approver", "auditor", "admin")),
    ],
) -> AgentResult:
    can_execute = body.allow_optimisation_execution and user.role != "auditor"
    provider = OllamaProvider(settings)
    agent = create_funding_agent(
        db=db,
        authorised_entity_id=body.entity_id,
        llm_provider=provider,
        allow_optimisation_execution=can_execute,
        parent_run_id=body.run_id,
    )
    ctx = AgentContext(
        user_id=user.username,
        user_role=user.role,
        entity_id=body.entity_id,
    )
    return await agent.run(
        AgentRequest(
            agent_id=FUNDING_AGENT_ID,
            input=body.prompt,
            context=ctx,
            run_id=body.run_id,
        )
    )

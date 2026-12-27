from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.agents.definitions.treasury_agent import (
    TREASURY_AGENT_ID,
    create_treasury_agent,
)
from app.agents.llm.ollama_provider import OllamaProvider
from app.agents.schemas.agent_context import AgentContext
from app.agents.schemas.agent_request import AgentRequest
from app.agents.schemas.agent_result import AgentResult
from app.core.config import Settings, get_settings
from app.core.jwt_auth import AuthenticatedUser, require_roles
from app.db.session import get_db

router = APIRouter(prefix="/agents/treasury", tags=["WF4 Treasury Coordination Agent"])


class TreasuryAgentRunRequest(BaseModel):
    prompt: str = Field(..., min_length=1, max_length=8000)
    entity_id: str = Field(default="BANK-DEMO-001", min_length=1, max_length=128)
    run_id: str | None = Field(default=None, max_length=128)
    allow_proposal_creation: bool = False
    allow_simulation_execution: bool = False


@router.post("/run", response_model=AgentResult)
async def run_treasury_agent(
    body: TreasuryAgentRunRequest,
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
    user: Annotated[
        AuthenticatedUser,
        Depends(require_roles("treasury_analyst", "treasury_approver", "auditor", "admin")),
    ],
) -> AgentResult:
    is_auditor = user.role == "auditor"
    provider = OllamaProvider(settings)
    agent = create_treasury_agent(
        db=db,
        authorised_entity_id=body.entity_id,
        authenticated_user=user.username,
        authenticated_role=user.role,
        llm_provider=provider,
        allow_proposal_creation=(body.allow_proposal_creation and not is_auditor),
        allow_simulation_execution=(body.allow_simulation_execution and not is_auditor),
    )
    ctx = AgentContext(
        user_id=user.username,
        user_role=user.role,
        entity_id=body.entity_id,
    )
    return await agent.run(
        AgentRequest(
            agent_id=TREASURY_AGENT_ID,
            input=body.prompt,
            context=ctx,
            run_id=body.run_id,
        )
    )

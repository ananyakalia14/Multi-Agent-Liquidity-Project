from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.agents.definitions.liquidity_agent import (
    LIQUIDITY_AGENT_ID,
    create_liquidity_agent,
)
from app.agents.llm.ollama_provider import OllamaProvider
from app.agents.schemas.agent_context import AgentContext
from app.agents.schemas.agent_request import AgentRequest
from app.agents.schemas.agent_result import AgentResult
from app.core.config import Settings, get_settings
from app.core.jwt_auth import AuthenticatedUser, require_roles
from app.db.session import get_db

router = APIRouter(prefix="/agents/liquidity", tags=["WF1 Liquidity Intelligence Agent"])


class LiquidityAgentRunRequest(BaseModel):
    prompt: str = Field(..., min_length=1, max_length=8000)
    entity_id: str = Field(default="BANK-DEMO-001", min_length=1, max_length=128)
    run_id: str | None = Field(default=None, max_length=128)
    allow_reconciliation_execution: bool = Field(
        default=False,
        description="Set true ONLY when explicitly asking the agent to run WF1 reconciliation.",
    )


@router.post("/run", response_model=AgentResult)
async def run_liquidity_agent(
    body: LiquidityAgentRunRequest,
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
    user: Annotated[
        AuthenticatedUser,
        Depends(require_roles("treasury_analyst", "treasury_approver", "auditor", "admin")),
    ],
) -> AgentResult:
    # Auditors are strictly read-only even if allow_reconciliation_execution=true is passed.
    can_execute_recon = body.allow_reconciliation_execution and user.role != "auditor"
    provider = OllamaProvider(settings)
    agent = create_liquidity_agent(
        db=db,
        authorised_entity_id=body.entity_id,
        llm_provider=provider,
        allow_reconciliation_execution=can_execute_recon,
    )
    ctx = AgentContext(
        user_id=user.username,
        user_role=user.role,
        entity_id=body.entity_id,
    )
    req = AgentRequest(
        agent_id=LIQUIDITY_AGENT_ID,
        input=body.prompt,
        context=ctx,
        run_id=body.run_id,
    )
    return await agent.run(req)

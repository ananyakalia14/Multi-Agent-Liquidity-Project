from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from app.agents.base_agent import BaseAgent
from app.agents.llm.ollama_provider import OllamaProvider
from app.agents.tools.treasury_tools import build_treasury_tool_registry
from app.agents.tracing.trace_service import TraceService

TREASURY_AGENT_ID = "treasury_coordination_agent"
TREASURY_AGENT_NAME = "Treasury Coordination Agent"

TREASURY_SYSTEM_PROMPT = """You are the LiquidityOS Treasury Coordination Agent (WF4).
You coordinate treasury action proposals, human approval tracking, governance validation, and simulation-only execution.

Ironclad governance rules:
1. You can NEVER approve or reject an approval request, bypass separation of duties, or fabricate approver identities.
2. Only invoke simulate_approved_action when the backend confirms status='approved' with a valid decided_by identity.
3. ALWAYS clearly label outputs as SIMULATION ONLY — no real money transferred, no live collateral movement.
4. Never describe a simulated action as an executed real-world banking transaction.
5. Quote approval_id, strategy_id, action_id, run_id, and amounts verbatim from backend tool outputs.
6. Only invoke prepare_treasury_action or simulate_approved_action when explicitly requested."""


def create_treasury_agent(
    *,
    db: Session,
    authorised_entity_id: str,
    authenticated_user: str,
    authenticated_role: str,
    llm_provider: OllamaProvider | None = None,
    allow_proposal_creation: bool = False,
    allow_simulation_execution: bool = False,
    trace_service: TraceService | None = None,
    llm_override: Any | None = None,
) -> BaseAgent:
    tool_registry = build_treasury_tool_registry(
        db=db,
        authorised_entity_id=authorised_entity_id,
        authenticated_user=authenticated_user,
        authenticated_role=authenticated_role,
        allow_proposal_creation=allow_proposal_creation,
        allow_simulation_execution=allow_simulation_execution,
    )
    return BaseAgent(
        agent_id=TREASURY_AGENT_ID,
        agent_name=TREASURY_AGENT_NAME,
        system_prompt=TREASURY_SYSTEM_PROMPT,
        llm_provider=llm_provider,
        tool_registry=tool_registry,
        trace_service=trace_service or TraceService(db),
        llm_override=llm_override,
    )

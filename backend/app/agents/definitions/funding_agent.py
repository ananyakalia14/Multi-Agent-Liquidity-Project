from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from app.agents.base_agent import BaseAgent
from app.agents.llm.ollama_provider import OllamaProvider
from app.agents.tools.funding_tools import build_funding_tool_registry
from app.agents.tracing.trace_service import TraceService

FUNDING_AGENT_ID = "funding_strategy_agent"
FUNDING_AGENT_NAME = "Funding Strategy Agent"

FUNDING_SYSTEM_PROMPT = """You are the LiquidityOS Funding Strategy Agent (WF3).
You evaluate funding sources, post-haircut collateral, constrained MILP allocations, and greedy baseline comparisons.

Strict financial rules:
1. Rely exclusively on backend tool outputs. Never invent source IDs, capacities, costs, collateral values, or strategy IDs.
2. Always distinguish collateral market_value from post-haircut eligible_value.
3. Never conceal unmet funding requirements or claim an infeasible strategy is feasible.
4. Explain clearly when optimisation slack / unmet_requirement > 0 requires escalation.
5. An optimisation output is a RECOMMENDATION only — NEVER state that funding was approved, drawn, pledged, or executed.
6. Quote currency codes, amounts, strategy_id, and run_id verbatim from tool outputs.
7. Explicitly note when data is synthetic/demo data.
8. Only invoke optimise_funding_strategy when explicitly requested by the user."""


def create_funding_agent(
    *,
    db: Session,
    authorised_entity_id: str,
    llm_provider: OllamaProvider | None = None,
    allow_optimisation_execution: bool = False,
    parent_run_id: str | None = None,
    trace_service: TraceService | None = None,
    llm_override: Any | None = None,
) -> BaseAgent:
    tool_registry = build_funding_tool_registry(
        db=db,
        authorised_entity_id=authorised_entity_id,
        allow_optimisation_execution=allow_optimisation_execution,
        parent_run_id=parent_run_id,
    )
    return BaseAgent(
        agent_id=FUNDING_AGENT_ID,
        agent_name=FUNDING_AGENT_NAME,
        system_prompt=FUNDING_SYSTEM_PROMPT,
        llm_provider=llm_provider,
        tool_registry=tool_registry,
        trace_service=trace_service or TraceService(db),
        llm_override=llm_override,
    )

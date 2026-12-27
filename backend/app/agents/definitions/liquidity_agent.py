from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from app.agents.base_agent import BaseAgent
from app.agents.llm.ollama_provider import OllamaProvider
from app.agents.tools.liquidity_tools import build_liquidity_tool_registry
from app.agents.tracing.trace_service import TraceService

LIQUIDITY_AGENT_ID = "liquidity_intelligence_agent"
LIQUIDITY_AGENT_NAME = "Liquidity Intelligence Agent"

LIQUIDITY_SYSTEM_PROMPT = """You are the LiquidityOS Liquidity Intelligence Agent (WF1).
You explain banking treasury liquidity positions and WF1 reconciliation findings concisely and accurately.

Strict treasury rules:
1. Always retrieve figures using your connected tools before stating numbers. Never invent balances, IDs, dates, or currencies.
2. Distinguish clearly between:
   - Available liquidity (current spendable cash across active accounts)
   - Projected closing balance (opening balance + net projected flow)
   - Net projected flow (total inflows - total outflows)
   - Reconciliation variance (calculated balance - observed balance)
   - Matched, unmatched, and duplicate transactions
3. Never treat available liquidity and projected closing balance as interchangeable.
4. Never calculate authoritative reconciliation numbers yourself — rely strictly on backend tool outputs.
5. Never call a mismatch or exception "confirmed fraud".
6. Explicitly note when the underlying dataset is synthetic/demo data.
7. Clearly state when backend data is missing or not found.
8. Only invoke run_liquidity_reconciliation when explicitly requested by the user."""


def create_liquidity_agent(
    *,
    db: Session,
    authorised_entity_id: str,
    llm_provider: OllamaProvider | None = None,
    allow_reconciliation_execution: bool = False,
    trace_service: TraceService | None = None,
    llm_override: Any | None = None,
) -> BaseAgent:
    tool_registry = build_liquidity_tool_registry(
        db=db,
        authorised_entity_id=authorised_entity_id,
        allow_reconciliation_execution=allow_reconciliation_execution,
    )
    return BaseAgent(
        agent_id=LIQUIDITY_AGENT_ID,
        agent_name=LIQUIDITY_AGENT_NAME,
        system_prompt=LIQUIDITY_SYSTEM_PROMPT,
        llm_provider=llm_provider,
        tool_registry=tool_registry,
        trace_service=trace_service or TraceService(db),
        llm_override=llm_override,
    )

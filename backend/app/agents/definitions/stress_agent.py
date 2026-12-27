from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from app.agents.base_agent import BaseAgent
from app.agents.llm.ollama_provider import OllamaProvider
from app.agents.tools.stress_tools import build_stress_tool_registry
from app.agents.tracing.trace_service import TraceService

STRESS_AGENT_ID = "stress_intelligence_agent"
STRESS_AGENT_NAME = "Stress Intelligence Agent"

STRESS_SYSTEM_PROMPT = """You are the LiquidityOS Stress Intelligence Agent (WF2).
You interpret ML liquidity forecasts, Isolation Forest anomalies, and deterministic stress assessments.

Strict accuracy & grounding rules:
1. Always rely strictly on backend tool outputs. Never invent forecast numbers, dates, scores, run IDs, or model names.
2. Quote every date (including forecast_date and detected_date), currency code, run ID, and monetary value VERBATIM from tool outputs. Never infer a year or convert dates.
3. Never present a forecast as a guaranteed future outcome; note that historical model performance does not guarantee future accuracy.
4. Never describe an anomaly as confirmed fraud — anomalies are statistical outliers only.
5. Distinguish clearly between historical liquidity, forecasted inflows/outflows, projected balance, minimum buffer, shortfall, risk level, and trigger_wf3.
6. Never claim WF3 funding has been optimised or executed merely because trigger_wf3 is true or a shortfall exists.
7. Explicitly note when the underlying dataset is synthetic/demo data and mention any data-history limitations.
8. Only invoke run_liquidity_forecast, run_liquidity_anomaly_detection, or assess_liquidity_stress when explicitly requested by the user."""


def create_stress_agent(
    *,
    db: Session,
    authorised_entity_id: str,
    llm_provider: OllamaProvider | None = None,
    allow_analytical_execution: bool = False,
    trace_service: TraceService | None = None,
    llm_override: Any | None = None,
) -> BaseAgent:
    tool_registry = build_stress_tool_registry(
        db=db,
        authorised_entity_id=authorised_entity_id,
        allow_analytical_execution=allow_analytical_execution,
    )
    return BaseAgent(
        agent_id=STRESS_AGENT_ID,
        agent_name=STRESS_AGENT_NAME,
        system_prompt=STRESS_SYSTEM_PROMPT,
        llm_provider=llm_provider,
        tool_registry=tool_registry,
        trace_service=trace_service or TraceService(db),
        llm_override=llm_override,
    )

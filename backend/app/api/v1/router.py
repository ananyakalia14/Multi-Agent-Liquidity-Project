from __future__ import annotations

from fastapi import APIRouter

from app.api.v1 import (
    agent_tools,
    agent_traces,
    analyses,
    financial_data,
    funding,
    funding_agent,
    governance,
    health,
    liquidity_agent,
    llm_settings,
    ml,
    orchestrator,
    reconciliation,
    stress_agent,
    treasury_agent,
    webhooks,
    workflows,
)

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(analyses.router)
api_router.include_router(workflows.router)
api_router.include_router(webhooks.router)
api_router.include_router(agent_tools.router)
api_router.include_router(agent_traces.router)
api_router.include_router(liquidity_agent.router)
api_router.include_router(stress_agent.router)
api_router.include_router(funding_agent.router)
api_router.include_router(treasury_agent.router)
api_router.include_router(orchestrator.router)
api_router.include_router(financial_data.router)
api_router.include_router(reconciliation.router)
api_router.include_router(ml.router)
api_router.include_router(funding.router)
api_router.include_router(governance.router)
api_router.include_router(llm_settings.router)

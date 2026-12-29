from __future__ import annotations

from typing import Any

import pytest
from langchain_core.messages import AIMessage
from sqlalchemy.orm import Session

from app.agents.agent_registry import AgentRegistry
from app.agents.base_agent import BaseAgent
from app.agents.definitions.stress_agent import STRESS_AGENT_ID, create_stress_agent
from app.agents.schemas.agent_context import AgentContext
from app.agents.schemas.agent_request import AgentRequest
from app.agents.tracing.trace_service import TraceService
from app.db.base import Base
from app.scripts.seed_synthetic_data import seed_dataset
from app.services.synthetic_data import generate_synthetic_dataset


class _MockLLM:
    def __init__(self, responses: list[Any], raise_exc: Exception | None = None):
        self._responses = list(responses)
        self._raise_exc = raise_exc
        self.calls = 0

    def bind_tools(self, _tools: list[Any]) -> _MockLLM:
        return self

    async def ainvoke(self, _messages: list[Any]) -> Any:
        if self._raise_exc is not None:
            raise self._raise_exc
        idx = min(self.calls, len(self._responses) - 1)
        self.calls += 1
        return self._responses[idx]


def _ctx(entity_id: str = "BANK-DEMO-001", role: str = "treasury_analyst") -> AgentContext:
    return AgentContext(user_id="alice", user_role=role, entity_id=entity_id)


@pytest.mark.asyncio
async def test_stress_agent_registration_and_tool_isolation(db_session: Session) -> None:
    Base.metadata.create_all(bind=db_session.get_bind())
    ro = create_stress_agent(
        db=db_session,
        authorised_entity_id="BANK-DEMO-001",
        allow_analytical_execution=False,
        llm_override=_MockLLM([AIMessage(content="ok")]),
    )
    assert isinstance(ro, BaseAgent)
    assert ro.agent_id == STRESS_AGENT_ID
    assert ro.tool_registry.has("get_liquidity_forecast")
    assert ro.tool_registry.has("get_liquidity_anomalies")
    assert ro.tool_registry.has("get_stress_assessment")
    assert not ro.tool_registry.has("run_liquidity_forecast")
    assert not ro.tool_registry.has("run_liquidity_anomaly_detection")
    assert not ro.tool_registry.has("assess_liquidity_stress")
    assert not ro.tool_registry.has("run_liquidity_reconciliation")

    rw = create_stress_agent(
        db=db_session,
        authorised_entity_id="BANK-DEMO-001",
        allow_analytical_execution=True,
        llm_override=_MockLLM([AIMessage(content="ok")]),
    )
    assert rw.tool_registry.has("run_liquidity_forecast")
    assert rw.tool_registry.has("run_liquidity_anomaly_detection")
    assert rw.tool_registry.has("assess_liquidity_stress")

    reg = AgentRegistry()
    reg.register(ro)
    assert reg.get(STRESS_AGENT_ID) is ro


@pytest.mark.asyncio
async def test_stress_agent_forecast_anomaly_and_stress_execution(db_session: Session) -> None:
    Base.metadata.create_all(bind=db_session.get_bind())
    ds = generate_synthetic_dataset(seed=42, history_days=45)
    seed_dataset(db_session, ds)
    trace_svc = TraceService(db_session)

    # 1. Explicit forecast + anomaly detection + stress assessment
    llm = _MockLLM(
        [
            AIMessage(
                content="",
                tool_calls=[
                    {
                        "id": "f1",
                        "name": "run_liquidity_forecast",
                        "args": {"entity_id": "BANK-DEMO-001", "horizon_days": 7},
                    },
                    {
                        "id": "a1",
                        "name": "run_liquidity_anomaly_detection",
                        "args": {"entity_id": "BANK-DEMO-001", "contamination": 0.05},
                    },
                    {
                        "id": "s1",
                        "name": "assess_liquidity_stress",
                        "args": {
                            "entity_id": "BANK-DEMO-001",
                            "projected_closing_balance": "110000000.00",
                            "stress_outflow": "40000000.00",
                            "minimum_buffer": "80000000.00",
                            "moderate_buffer": "95000000.00",
                        },
                    },
                ],
            ),
            AIMessage(content="Forecast, anomaly scan, and stress assessment complete."),
        ]
    )
    agent = create_stress_agent(
        db=db_session,
        authorised_entity_id="BANK-DEMO-001",
        allow_analytical_execution=True,
        trace_service=trace_svc,
        llm_override=llm,
    )
    res = await agent.run(
        AgentRequest(agent_id=STRESS_AGENT_ID, input="Run WF2 analytics", context=_ctx())
    )
    assert res.status == "completed"
    assert res.tool_calls_count == 3
    trace = TraceService.get_trace_with_events(db_session, res.trace_id)
    assert trace is not None
    assert [e.tool_name for e in trace.events if e.event_type == "tool.completed"] == [
        "run_liquidity_forecast",
        "run_liquidity_anomaly_detection",
        "assess_liquidity_stress",
    ]

    # 2. Read-only retrieval of persisted outputs
    llm_ro = _MockLLM(
        [
            AIMessage(
                content="",
                tool_calls=[
                    {"id": "gf", "name": "get_liquidity_forecast", "args": {"entity_id": "BANK-DEMO-001"}},
                    {"id": "ga", "name": "get_liquidity_anomalies", "args": {"entity_id": "BANK-DEMO-001"}},
                    {"id": "gs", "name": "get_stress_assessment", "args": {"entity_id": "BANK-DEMO-001"}},
                ],
            ),
            AIMessage(content="Retrieved all persisted WF2 records."),
        ]
    )
    ro_agent = create_stress_agent(
        db=db_session,
        authorised_entity_id="BANK-DEMO-001",
        allow_analytical_execution=False,
        llm_override=llm_ro,
    )
    res_ro = await ro_agent.run(
        AgentRequest(agent_id=STRESS_AGENT_ID, input="Explain latest WF2 results", context=_ctx())
    )
    assert res_ro.status == "completed"
    assert res_ro.tool_calls_count == 3


@pytest.mark.asyncio
async def test_stress_agent_scope_readonly_and_provider_error(db_session: Session) -> None:
    Base.metadata.create_all(bind=db_session.get_bind())

    # Cross-entity rejected
    a_scope = create_stress_agent(
        db=db_session,
        authorised_entity_id="BANK-DEMO-001",
        llm_override=_MockLLM(
            [
                AIMessage(
                    content="",
                    tool_calls=[
                        {"id": "x1", "name": "get_liquidity_forecast", "args": {"entity_id": "OTHER-BANK"}}
                    ],
                )
            ]
        ),
    )
    r_scope = await a_scope.run(AgentRequest(agent_id=STRESS_AGENT_ID, input="Read other", context=_ctx()))
    assert r_scope.status == "failed" and r_scope.error_code == "tool_execution_error"

    # Read-only blocks analytical run
    a_ro = create_stress_agent(
        db=db_session,
        authorised_entity_id="BANK-DEMO-001",
        allow_analytical_execution=False,
        llm_override=_MockLLM(
            [
                AIMessage(
                    content="",
                    tool_calls=[
                        {"id": "x2", "name": "run_liquidity_forecast", "args": {"entity_id": "BANK-DEMO-001"}}
                    ],
                )
            ]
        ),
    )
    r_ro = await a_ro.run(AgentRequest(agent_id=STRESS_AGENT_ID, input="Forecast", context=_ctx()))
    assert r_ro.status == "failed" and r_ro.error_code == "unknown_tool"

    # Provider failure traced honestly
    a_err = create_stress_agent(
        db=db_session,
        authorised_entity_id="BANK-DEMO-001",
        trace_service=TraceService(db_session),
        llm_override=_MockLLM([], raise_exc=RuntimeError("Ollama down")),
    )
    r_err = await a_err.run(AgentRequest(agent_id=STRESS_AGENT_ID, input="Status?", context=_ctx()))
    assert r_err.status == "failed" and r_err.error_code == "llm_provider_error"


@pytest.mark.asyncio
async def test_stress_lookup_accepts_null_like_ids(db_session: Session) -> None:
    from app.agents.tools.stress_tools import (
        GetByRunOrEntityArgs, GetStressAssessmentArgs, build_stress_tool_registry,
    )
    entity = "BANK-DEMO-001"
    for value in (None, "", " null ", "None", "latest"):
        assert GetByRunOrEntityArgs(entity_id=entity, run_id=value).run_id is None
        args = GetStressAssessmentArgs(entity_id=entity, run_id=value, assessment_id=value)
        assert args.run_id is None and args.assessment_id is None
    assert GetByRunOrEntityArgs(entity_id=entity, run_id="RUN-123").run_id == "RUN-123"

    Base.metadata.create_all(bind=db_session.get_bind())
    seed_dataset(db_session, generate_synthetic_dataset(seed=42, history_days=45))
    reg = build_stress_tool_registry(db=db_session, authorised_entity_id=entity)
    latest = await reg.get("get_stress_assessment").execute_validated(
        {"entity_id": entity, "run_id": "null", "assessment_id": "None"}
    )
    assert latest["status"] == "ok"
    assert latest["run_id"]
    missing = await reg.get("get_stress_assessment").execute_validated(
        {"entity_id": entity, "run_id": "RUN-DOES-NOT-EXIST"}
    )
    assert missing["status"] == "not_found"

from __future__ import annotations

from typing import Any

import pytest
from langchain_core.messages import AIMessage
from sqlalchemy.orm import Session

from app.agents.agent_registry import AgentRegistry
from app.agents.base_agent import BaseAgent
from app.agents.definitions.liquidity_agent import (
    LIQUIDITY_AGENT_ID,
    create_liquidity_agent,
)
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
async def test_liquidity_agent_registration_and_tool_separation(db_session: Session) -> None:
    Base.metadata.create_all(bind=db_session.get_bind())
    ro_agent = create_liquidity_agent(
        db=db_session,
        authorised_entity_id="BANK-DEMO-001",
        allow_reconciliation_execution=False,
        llm_override=_MockLLM([AIMessage(content="ok")]),
    )
    assert isinstance(ro_agent, BaseAgent)
    assert ro_agent.agent_id == LIQUIDITY_AGENT_ID
    assert ro_agent.tool_registry.has("get_liquidity_position")
    assert ro_agent.tool_registry.has("get_reconciliation_report")
    assert ro_agent.tool_registry.has("get_reconciliation_exceptions")
    assert ro_agent.tool_registry.has("get_liquidity_summary")
    assert not ro_agent.tool_registry.has("run_liquidity_reconciliation")

    rw_agent = create_liquidity_agent(
        db=db_session,
        authorised_entity_id="BANK-DEMO-001",
        allow_reconciliation_execution=True,
        llm_override=_MockLLM([AIMessage(content="ok")]),
    )
    assert rw_agent.tool_registry.has("run_liquidity_reconciliation")

    reg = AgentRegistry()
    reg.register(ro_agent)
    assert reg.get(LIQUIDITY_AGENT_ID) is ro_agent


@pytest.mark.asyncio
async def test_liquidity_position_recon_report_and_exceptions_flow(db_session: Session) -> None:
    Base.metadata.create_all(bind=db_session.get_bind())
    ds = generate_synthetic_dataset(seed=42, history_days=14)
    seed_dataset(db_session, ds)

    # 1. Position + Summary retrieval
    llm_pos = _MockLLM(
        [
            AIMessage(
                content="",
                tool_calls=[
                    {
                        "id": "p1",
                        "name": "get_liquidity_position",
                        "args": {"entity_id": "BANK-DEMO-001"},
                    }
                ],
            ),
            AIMessage(content="Position retrieved from backend (synthetic data)."),
        ]
    )
    agent = create_liquidity_agent(
        db=db_session,
        authorised_entity_id="BANK-DEMO-001",
        allow_reconciliation_execution=True,
        trace_service=TraceService(db_session),
        llm_override=llm_pos,
    )
    res_pos = await agent.run(
        AgentRequest(agent_id=LIQUIDITY_AGENT_ID, input="Show liquidity position", context=_ctx())
    )
    assert res_pos.status == "completed"
    assert res_pos.tool_calls_count == 1
    trace = TraceService.get_trace_with_events(db_session, res_pos.trace_id)
    assert trace is not None
    assert [e.event_type for e in trace.events] == [
        "agent.started",
        "llm.requested",
        "llm.responded",
        "tool.started",
        "tool.completed",
        "llm.requested",
        "llm.responded",
        "agent.completed",
    ]

    # 2. Explicit reconciliation execution
    llm_recon = _MockLLM(
        [
            AIMessage(
                content="",
                tool_calls=[
                    {
                        "id": "r1",
                        "name": "run_liquidity_reconciliation",
                        "args": {"entity_id": "BANK-DEMO-001", "currency": "USD"},
                    }
                ],
            ),
            AIMessage(content="Reconciliation executed."),
        ]
    )
    agent_r = create_liquidity_agent(
        db=db_session,
        authorised_entity_id="BANK-DEMO-001",
        allow_reconciliation_execution=True,
        llm_override=llm_recon,
    )
    res_r = await agent_r.run(
        AgentRequest(agent_id=LIQUIDITY_AGENT_ID, input="Run reconciliation now", context=_ctx())
    )
    assert res_r.status == "completed"
    assert res_r.tool_calls_count == 1

    # 3. Report & exceptions retrieval (missing run handled cleanly)
    llm_miss = _MockLLM(
        [
            AIMessage(
                content="",
                tool_calls=[
                    {
                        "id": "m1",
                        "name": "get_reconciliation_report",
                        "args": {"run_id": "RUN-DOES-NOT-EXIST"},
                    },
                    {
                        "id": "m2",
                        "name": "get_reconciliation_exceptions",
                        "args": {"run_id": "RUN-DOES-NOT-EXIST"},
                    },
                ],
            ),
            AIMessage(content="Report was not found."),
        ]
    )
    agent_m = create_liquidity_agent(
        db=db_session,
        authorised_entity_id="BANK-DEMO-001",
        allow_reconciliation_execution=False,
        llm_override=llm_miss,
    )
    res_m = await agent_m.run(
        AgentRequest(agent_id=LIQUIDITY_AGENT_ID, input="Explain missing report", context=_ctx())
    )
    assert res_m.status == "completed"
    assert res_m.tool_calls_count == 2


@pytest.mark.asyncio
async def test_entity_scope_violation_and_informational_block_and_provider_error(
    db_session: Session,
) -> None:
    Base.metadata.create_all(bind=db_session.get_bind())

    # Cross-entity access rejected
    a_scope = create_liquidity_agent(
        db=db_session,
        authorised_entity_id="BANK-DEMO-001",
        llm_override=_MockLLM(
            [
                AIMessage(
                    content="",
                    tool_calls=[
                        {
                            "id": "s1",
                            "name": "get_liquidity_position",
                            "args": {"entity_id": "OTHER-BANK-999"},
                        }
                    ],
                )
            ]
        ),
    )
    r_scope = await a_scope.run(
        AgentRequest(agent_id=LIQUIDITY_AGENT_ID, input="Read other bank", context=_ctx())
    )
    assert r_scope.status == "failed"
    assert r_scope.error_code == "tool_execution_error"

    # Informational mode cannot invoke reconciliation tool
    a_ro = create_liquidity_agent(
        db=db_session,
        authorised_entity_id="BANK-DEMO-001",
        allow_reconciliation_execution=False,
        llm_override=_MockLLM(
            [
                AIMessage(
                    content="",
                    tool_calls=[
                        {
                            "id": "r1",
                            "name": "run_liquidity_reconciliation",
                            "args": {"entity_id": "BANK-DEMO-001"},
                        }
                    ],
                )
            ]
        ),
    )
    r_ro = await a_ro.run(
        AgentRequest(agent_id=LIQUIDITY_AGENT_ID, input="Explain liquidity", context=_ctx())
    )
    assert r_ro.status == "failed"
    assert r_ro.error_code == "unknown_tool"

    # Ollama failure traced cleanly
    a_err = create_liquidity_agent(
        db=db_session,
        authorised_entity_id="BANK-DEMO-001",
        trace_service=TraceService(db_session),
        llm_override=_MockLLM([], raise_exc=RuntimeError("Ollama unreachable")),
    )
    r_err = await a_err.run(
        AgentRequest(agent_id=LIQUIDITY_AGENT_ID, input="Status?", context=_ctx())
    )
    assert r_err.status == "failed"
    assert r_err.error_code == "llm_provider_error"
    assert r_err.metadata["user_id"] == "alice"
    assert r_err.metadata["user_role"] == "treasury_analyst"

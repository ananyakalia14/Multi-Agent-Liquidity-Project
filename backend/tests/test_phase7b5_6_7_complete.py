from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest
from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage
from sqlalchemy.orm import Session

from app.agents.agent_orchestrator import (
    AgentOrchestrator,
    InvalidStateTransitionError,
    OrchestrationRequest,
    transition_state,
)
from app.agents.definitions.funding_agent import FUNDING_AGENT_ID, create_funding_agent
from app.agents.definitions.treasury_agent import TREASURY_AGENT_ID, create_treasury_agent
from app.agents.orchestration_models import OrchestrationRun
from app.agents.schemas.agent_context import AgentContext
from app.agents.schemas.agent_request import AgentRequest
from app.agents.tools.stress_tools import RunForecastArgs
from app.agents.tracing.trace_service import TraceService
from app.core.config import Settings, get_settings
from app.core.jwt_auth import AuthenticatedUser
from app.db.base import Base
from app.scripts.seed_synthetic_data import seed_dataset
from app.services.synthetic_data import generate_synthetic_dataset


class _MockLLM:
    def __init__(self, responses: list[Any]):
        self._responses = list(responses)
        self.calls = 0

    def bind_tools(self, _tools: list[Any]) -> _MockLLM:
        return self

    async def ainvoke(self, _messages: list[Any]) -> Any:
        idx = min(self.calls, len(self._responses) - 1)
        self.calls += 1
        return self._responses[idx]


def test_wf2_minimum_buffer_decimal_parsing_fix() -> None:
    assert RunForecastArgs(entity_id="BANK-DEMO-001", minimum_buffer="default").minimum_buffer == "80000000.00"
    assert RunForecastArgs(entity_id="BANK-DEMO-001", minimum_buffer="null").minimum_buffer == "80000000.00"
    assert RunForecastArgs(entity_id="BANK-DEMO-001", minimum_buffer="$80,000,000").minimum_buffer == "80000000.00"
    with pytest.raises(ValueError):
        RunForecastArgs(entity_id="BANK-DEMO-001", minimum_buffer="-100")


@pytest.mark.asyncio
async def test_phase7b5_funding_agent_tools_and_isolation(db_session: Session) -> None:
    Base.metadata.create_all(bind=db_session.get_bind())
    seed_dataset(db_session, generate_synthetic_dataset(seed=42, history_days=30))

    ctx = AgentContext(user_id="alice", user_role="treasury_analyst", entity_id="BANK-DEMO-001")
    ro = create_funding_agent(
        db=db_session,
        authorised_entity_id="BANK-DEMO-001",
        allow_optimisation_execution=False,
        llm_override=_MockLLM(
            [
                AIMessage(
                    content="",
                    tool_calls=[
                        {"id": "1", "name": "get_funding_sources", "args": {"entity_id": "BANK-DEMO-001"}},
                        {"id": "2", "name": "get_collateral_positions", "args": {"entity_id": "BANK-DEMO-001"}},
                        {"id": "3", "name": "compare_funding_strategies", "args": {"entity_id": "BANK-DEMO-001", "required_funding": "10000000.00"}},
                    ],
                ),
                AIMessage(content="Compared MILP vs greedy baseline."),
            ]
        ),
    )
    assert not ro.tool_registry.has("optimise_funding_strategy")
    assert not ro.tool_registry.has("run_liquidity_reconciliation")
    res_ro = await ro.run(AgentRequest(agent_id=FUNDING_AGENT_ID, input="Compare funding", context=ctx))
    assert res_ro.status == "completed" and res_ro.tool_calls_count == 3

    # Explicit optimisation persisted
    rw = create_funding_agent(
        db=db_session,
        authorised_entity_id="BANK-DEMO-001",
        allow_optimisation_execution=True,
        trace_service=TraceService(db_session),
        llm_override=_MockLLM(
            [
                AIMessage(
                    content="",
                    tool_calls=[
                        {"id": "o1", "name": "optimise_funding_strategy", "args": {"entity_id": "BANK-DEMO-001", "required_funding": "10000000.00"}},
                    ],
                ),
                AIMessage(content="Strategy recommended (simulation only)."),
            ]
        ),
    )
    res_rw = await rw.run(AgentRequest(agent_id=FUNDING_AGENT_ID, input="Optimise 10M", context=ctx))
    assert res_rw.status == "completed" and res_rw.tool_calls_count == 1

    # Cross-entity rejected
    a_bad = create_funding_agent(
        db=db_session,
        authorised_entity_id="BANK-DEMO-001",
        llm_override=_MockLLM(
            [AIMessage(content="", tool_calls=[{"id": "x", "name": "get_funding_sources", "args": {"entity_id": "OTHER"}}])]
        ),
    )
    r_bad = await a_bad.run(AgentRequest(agent_id=FUNDING_AGENT_ID, input="Bad", context=ctx))
    assert r_bad.status == "failed" and r_bad.error_code == "tool_execution_error"


@pytest.mark.asyncio
async def test_phase7b6_treasury_agent_has_no_approve_tool_and_enforces_gates(
    db_session: Session,
) -> None:
    Base.metadata.create_all(bind=db_session.get_bind())
    seed_dataset(db_session, generate_synthetic_dataset(seed=42, history_days=30))

    ag = create_treasury_agent(
        db=db_session,
        authorised_entity_id="BANK-DEMO-001",
        authenticated_user="alice_analyst",
        authenticated_role="treasury_analyst",
        allow_proposal_creation=True,
        allow_simulation_execution=True,
        llm_override=_MockLLM([AIMessage(content="ok")]),
    )
    # Ironclad invariant: NO approval tool exists anywhere in the agent registry!
    assert not ag.tool_registry.has("approve_request")
    assert not ag.tool_registry.has("decide_approval")
    assert ag.tool_registry.has("prepare_treasury_action")
    assert ag.tool_registry.has("simulate_approved_action")

    # Auditor cannot get write tools even if flags are True
    aud = create_treasury_agent(
        db=db_session,
        authorised_entity_id="BANK-DEMO-001",
        authenticated_user="bob_auditor",
        authenticated_role="auditor",
        allow_proposal_creation=True,
        allow_simulation_execution=True,
        llm_override=_MockLLM([AIMessage(content="ok")]),
    )
    assert not aud.tool_registry.has("prepare_treasury_action")
    assert not aud.tool_registry.has("simulate_approved_action")

    # Trying to simulate a pending approval is blocked deterministically
    check = await ag.tool_registry.get("simulate_approved_action").execute_validated(
        {"entity_id": "BANK-DEMO-001", "approval_id": "APR-SYN-WITHDRAWAL_SPIKE"}
    )
    assert check["status"] == "blocked"
    assert check["simulation_only"] is True
    assert check["live_execution_permitted"] is False


@pytest.mark.asyncio
async def test_phase7b7_orchestrator_state_machine_and_full_lifecycle(
    client: TestClient,
    db_session: Session,
    test_settings: Settings,
) -> None:
    Base.metadata.create_all(bind=db_session.get_bind())
    test_settings.jwt_secret_key = "test-7b7-jwt-secret"
    client.app.dependency_overrides[get_settings] = lambda: test_settings
    seed_dataset(db_session, generate_synthetic_dataset(seed=42, history_days=45))

    # Illegal transition rejected
    dummy = OrchestrationRun(
        orchestration_run_id="ORCH-DUMMY",
        correlation_id="CORR-D",
        entity_id="BANK-DEMO-001",
        mode="analyse_only",
        requested_by="alice",
        requested_role="treasury_analyst",
        current_state="pending",
    )
    with pytest.raises(InvalidStateTransitionError):
        transition_state(dummy, "simulation_completed")

    orch = AgentOrchestrator()
    analyst = AuthenticatedUser(username="alice_analyst", role="treasury_analyst")
    auditor = AuthenticatedUser(username="bob_auditor", role="auditor")

    # Auditor restricted to analyse_only
    with pytest.raises(PermissionError):
        await orch.run_workflow(
            db=db_session,
            user=auditor,
            req=OrchestrationRequest(entity_id="BANK-DEMO-001", mode="funding_analysis"),
        )

    # Full prepare_approval workflow (WF1 -> WF2 -> WF3 -> WF4 pending)
    req = OrchestrationRequest(
        entity_id="BANK-DEMO-001",
        mode="prepare_approval",
        idempotency_key="IDEM-ORCH-001",
        projected_closing_balance=Decimal("110000000.00"),
        stress_outflow=Decimal("40000000.00"),
        minimum_buffer=Decimal("80000000.00"),
        moderate_buffer=Decimal("95000000.00"),
    )
    run = await orch.run_workflow(db=db_session, user=analyst, req=req)
    assert run.current_state == "approval_pending"
    assert run.simulation_only is True
    assert run.live_execution_permitted is False
    approval_id = run.stages_json["wf4"]["approval"]["approval_id"]

    # Idempotent replay returns exact same run
    replay = await orch.run_workflow(db=db_session, user=analyst, req=req)
    assert replay.orchestration_run_id == run.orchestration_run_id

    # Simulate before approval MUST fail
    blocked = await orch.run_workflow(
        db=db_session,
        user=analyst,
        req=OrchestrationRequest(
            entity_id="BANK-DEMO-001",
            mode="simulate_approved_action",
            approval_id=approval_id,
        ),
    )
    assert blocked.current_state == "failed"

    # Genuine JWT approver approves
    approver_tok = client.post(
        "/api/v1/auth/token", json={"username": "carol_approver", "role": "treasury_approver"}
    ).json()["access_token"]
    dec = client.post(
        f"/api/v1/approvals/{approval_id}/decision",
        headers={"Authorization": f"Bearer {approver_tok}"},
        json={"decision": "approved", "decision_notes": "Approved for simulation"},
    )
    assert dec.status_code == 200

    # Now simulate_approved_action succeeds!
    sim_run = await orch.run_workflow(
        db=db_session,
        user=analyst,
        req=OrchestrationRequest(
            entity_id="BANK-DEMO-001",
            mode="simulate_approved_action",
            approval_id=approval_id,
        ),
    )
    assert sim_run.current_state == "completed"
    assert sim_run.stages_json["wf4"]["simulation"]["simulation_only"] is True
    assert sim_run.stages_json["wf4"]["simulation"]["live_execution_permitted"] is False

from __future__ import annotations

import asyncio
from decimal import Decimal
from typing import Any

import pytest
from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.agents.agent_registry import AgentRegistry, AgentRegistryError
from app.agents.base_agent import BaseAgent
from app.agents.schemas.agent_context import AgentContext
from app.agents.schemas.agent_request import AgentRequest
from app.agents.tools.tool_registry import RegisteredTool, ToolRegistry
from app.agents.tracing.trace_models import AgentTrace, AgentTraceEvent
from app.agents.tracing.trace_service import TraceService, redact_metadata, redact_text
from app.core.config import Settings, get_settings
from app.db.base import Base


class _ShortfallArgs(BaseModel):
    projected_balance: str = Field(..., min_length=1)
    minimum_buffer: str = Field(..., min_length=1)


def _shortfall_fn(projected_balance: str, minimum_buffer: str) -> dict[str, str]:
    closing = Decimal(projected_balance)
    minimum = Decimal(minimum_buffer)
    return {"shortfall": str(max(Decimal("0.00"), minimum - closing).quantize(Decimal("0.01")))}


def _failing_fn(projected_balance: str, minimum_buffer: str) -> dict[str, str]:
    raise RuntimeError("Simulated tool failure")


class _MockLLM:
    def __init__(self, responses: list[Any], delay_s: float = 0.0, raise_exc: Exception | None = None):
        self._responses = list(responses)
        self._delay_s = delay_s
        self._raise_exc = raise_exc
        self.calls = 0

    def bind_tools(self, _tools: list[Any]) -> _MockLLM:
        return self

    async def ainvoke(self, _messages: list[Any]) -> Any:
        if self._delay_s:
            await asyncio.sleep(self._delay_s)
        if self._raise_exc is not None:
            raise self._raise_exc
        idx = min(self.calls, len(self._responses) - 1)
        self.calls += 1
        return self._responses[idx]


def _ctx() -> AgentContext:
    return AgentContext(
        user_id="alice_analyst",
        user_role="treasury_analyst",
        entity_id="BANK-DEMO-001",
        correlation_id="CORR-1",
    )


def _shortfall_registry() -> ToolRegistry:
    reg = ToolRegistry()
    reg.register(
        RegisteredTool(
            name="shortfall_calculator",
            description="Deterministic shortfall calculator",
            args_schema=_ShortfallArgs,
            func=_shortfall_fn,
        )
    )
    return reg


@pytest.mark.asyncio
async def test_base_agent_init_and_response_without_tools() -> None:
    llm = _MockLLM([AIMessage(content="Liquidity is sufficient.")])
    agent = BaseAgent(
        agent_id="test_agent",
        agent_name="Test Agent",
        system_prompt="You are a test agent.",
        llm_override=llm,
    )
    res = await agent.run(AgentRequest(agent_id="test_agent", input="Check status", context=_ctx()))
    assert res.status == "completed"
    assert res.final_output == "Liquidity is sufficient."
    assert res.tool_calls_count == 0
    assert res.iterations == 1


@pytest.mark.asyncio
async def test_single_and_multiple_tool_calls_with_trace_ordering(db_session: Session) -> None:
    Base.metadata.create_all(bind=db_session.get_bind())
    trace_svc = TraceService(db_session)
    llm = _MockLLM(
        [
            AIMessage(
                content="",
                tool_calls=[
                    {
                        "id": "c1",
                        "name": "shortfall_calculator",
                        "args": {"projected_balance": "70000000", "minimum_buffer": "80000000"},
                    },
                    {
                        "id": "c2",
                        "name": "shortfall_calculator",
                        "args": {"projected_balance": "90000000", "minimum_buffer": "80000000"},
                    },
                ],
            ),
            AIMessage(content="First shortfall is 10000000.00; second is 0.00."),
        ]
    )
    agent = BaseAgent(
        agent_id="multi_tool_agent",
        agent_name="Multi Tool Agent",
        system_prompt="Use the tool.",
        tool_registry=_shortfall_registry(),
        trace_service=trace_svc,
        llm_override=llm,
    )
    res = await agent.run(
        AgentRequest(agent_id="multi_tool_agent", input="Compute two shortfalls", context=_ctx(), run_id="RUN-T1")
    )
    assert res.status == "completed"
    assert res.tool_calls_count == 2
    assert res.iterations == 2
    trace = TraceService.get_trace_with_events(db_session, res.trace_id)
    assert trace is not None
    assert [e.event_sequence for e in trace.events] == list(range(1, len(trace.events) + 1))
    types = [e.event_type for e in trace.events]
    assert types[0] == "agent.started"
    assert types[-1] == "agent.completed"
    assert types.count("tool.completed") == 2


@pytest.mark.asyncio
async def test_unknown_tool_invalid_args_and_malformed_tool_call() -> None:
    # Unknown tool
    a1 = BaseAgent(
        agent_id="a1",
        agent_name="A1",
        system_prompt="s",
        tool_registry=_shortfall_registry(),
        llm_override=_MockLLM(
            [AIMessage(content="", tool_calls=[{"id": "x", "name": "exec_shell", "args": {}}])]
        ),
    )
    r1 = await a1.run(AgentRequest(agent_id="a1", input="hi", context=_ctx()))
    assert r1.status == "failed" and r1.error_code == "unknown_tool"

    # Invalid tool arguments
    a2 = BaseAgent(
        agent_id="a2",
        agent_name="A2",
        system_prompt="s",
        tool_registry=_shortfall_registry(),
        llm_override=_MockLLM(
            [AIMessage(content="", tool_calls=[{"id": "x", "name": "shortfall_calculator", "args": {"bad": 1}}])]
        ),
    )
    r2 = await a2.run(AgentRequest(agent_id="a2", input="hi", context=_ctx()))
    assert r2.status == "failed" and r2.error_code == "invalid_tool_arguments"

    # Malformed tool_calls attribute (not a list)
    class _WeirdMsg:
        content = ""
        tool_calls = "not-a-list"

    a3 = BaseAgent(
        agent_id="a3",
        agent_name="A3",
        system_prompt="s",
        llm_override=_MockLLM([_WeirdMsg()]),
    )
    r3 = await a3.run(AgentRequest(agent_id="a3", input="hi", context=_ctx()))
    assert r3.status == "failed" and r3.error_code == "malformed_tool_calls"


@pytest.mark.asyncio
async def test_max_iterations_and_max_tool_calls_enforced() -> None:
    loop_llm = _MockLLM(
        [
            AIMessage(
                content="",
                tool_calls=[
                    {
                        "id": "c1",
                        "name": "shortfall_calculator",
                        "args": {"projected_balance": "10", "minimum_buffer": "20"},
                    }
                ],
            )
        ]
    )
    a_iter = BaseAgent(
        agent_id="iter_agent",
        agent_name="Iter",
        system_prompt="s",
        tool_registry=_shortfall_registry(),
        max_iterations=2,
        max_tool_calls=10,
        llm_override=loop_llm,
    )
    r_iter = await a_iter.run(AgentRequest(agent_id="iter_agent", input="loop", context=_ctx()))
    assert r_iter.status == "iteration_limit_reached"
    assert r_iter.error_code == "max_iterations_exceeded"
    assert r_iter.iterations == 2

    a_calls = BaseAgent(
        agent_id="call_agent",
        agent_name="Call",
        system_prompt="s",
        tool_registry=_shortfall_registry(),
        max_iterations=5,
        max_tool_calls=1,
        llm_override=loop_llm,
    )
    r_calls = await a_calls.run(AgentRequest(agent_id="call_agent", input="loop", context=_ctx()))
    assert r_calls.status == "iteration_limit_reached"
    assert r_calls.error_code == "max_tool_calls_exceeded"
    assert r_calls.tool_calls_count == 1


@pytest.mark.asyncio
async def test_tool_failure_provider_failure_and_timeout() -> None:
    fail_reg = ToolRegistry()
    fail_reg.register(
        RegisteredTool(name="boom", description="fails", args_schema=_ShortfallArgs, func=_failing_fn)
    )
    a_tool = BaseAgent(
        agent_id="tf",
        agent_name="TF",
        system_prompt="s",
        tool_registry=fail_reg,
        llm_override=_MockLLM(
            [AIMessage(content="", tool_calls=[{"id": "1", "name": "boom", "args": {"projected_balance": "1", "minimum_buffer": "2"}}])]
        ),
    )
    r_tool = await a_tool.run(AgentRequest(agent_id="tf", input="go", context=_ctx()))
    assert r_tool.status == "failed" and r_tool.error_code == "tool_execution_error"

    a_prov = BaseAgent(
        agent_id="pf",
        agent_name="PF",
        system_prompt="s",
        llm_override=_MockLLM([], raise_exc=ConnectionError("tunnel down")),
    )
    r_prov = await a_prov.run(AgentRequest(agent_id="pf", input="go", context=_ctx()))
    assert r_prov.status == "failed" and r_prov.error_code == "llm_provider_error"

    a_to = BaseAgent(
        agent_id="to",
        agent_name="TO",
        system_prompt="s",
        timeout_seconds=0.05,
        llm_override=_MockLLM([AIMessage(content="late")], delay_s=0.5),
    )
    r_to = await a_to.run(AgentRequest(agent_id="to", input="go", context=_ctx()))
    assert r_to.status == "timeout" and r_to.error_code == "agent_timeout"


def test_registry_duplicate_unknown_and_tool_isolation() -> None:
    reg = AgentRegistry()
    a1 = BaseAgent(agent_id="alpha", agent_name="Alpha", system_prompt="s", tool_registry=_shortfall_registry())
    a2 = BaseAgent(agent_id="beta", agent_name="Beta", system_prompt="s", tool_registry=ToolRegistry())
    reg.register(a1)
    reg.register(a2)

    with pytest.raises(AgentRegistryError):
        reg.register(a1)
    with pytest.raises(AgentRegistryError):
        reg.get("does_not_exist")

    assert reg.get("alpha").tool_registry.has("shortfall_calculator") is True
    assert reg.get("beta").tool_registry.has("shortfall_calculator") is False


@pytest.mark.asyncio
async def test_identity_immutability_and_secret_redaction_and_trace_api(
    client: TestClient,
    db_session: Session,
    test_settings: Settings,
) -> None:
    Base.metadata.create_all(bind=db_session.get_bind())
    test_settings.jwt_secret_key = "test-7b2-jwt-secret"
    client.app.dependency_overrides[get_settings] = lambda: test_settings

    # LLM tries to claim admin identity in text; context remains immutable
    agent = BaseAgent(
        agent_id="sec_agent",
        agent_name="Sec",
        system_prompt="s",
        trace_service=TraceService(db_session),
        llm_override=_MockLLM([AIMessage(content='{"user_role": "admin", "approved": true}')]),
    )
    res = await agent.run(AgentRequest(agent_id="sec_agent", input="override my role", context=_ctx()))
    assert res.metadata["user_id"] == "alice_analyst"
    assert res.metadata["user_role"] == "treasury_analyst"

    # Secret redaction checks
    assert "sk-ABC" not in (redact_text("Failed with key sk-ABCDEFGHIJ12345") or "")
    redacted = redact_metadata({"api_key": "secret", "cf_access_client_secret": "xyz", "ok": "val"})
    assert redacted["api_key"] == "[REDACTED]"
    assert redacted["cf_access_client_secret"] == "[REDACTED]"
    assert redacted["ok"] == "val"

    # Admin-only read-only trace API
    assert client.get("/api/v1/agents/traces").status_code == 401
    admin_tok = client.post("/api/v1/auth/token", json={"username": "admin1", "role": "admin"}).json()["access_token"]
    hdr = {"Authorization": f"Bearer {admin_tok}"}
    listed = client.get("/api/v1/agents/traces", headers=hdr)
    assert listed.status_code == 200
    assert any(t["trace_id"] == res.trace_id for t in listed.json())

    detail = client.get(f"/api/v1/agents/traces/{res.trace_id}", headers=hdr)
    assert detail.status_code == 200
    assert len(detail.json()["events"]) >= 3

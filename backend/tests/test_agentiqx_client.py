from __future__ import annotations

import json

import httpx
import pytest

from app.core.config import Settings
from app.integrations.agentiqx.client import AgentiQXClient
from app.integrations.agentiqx.errors import (
    AgentiQXAuthError,
    AgentiQXInvalidSchemaError,
    AgentiQXNotConfiguredError,
    AgentiQXRemoteError,
)


def _settings(**overrides) -> Settings:
    defaults = dict(
        agentiqx_base_url="https://agentiqx.example.test",
        agentiqx_api_key="dummy-key-never-real",
        agentiqx_auth_header="Authorization",
        agentiqx_auth_scheme="Bearer",
        agentiqx_request_format="envelope",
        agentiqx_wf1_flow_id="FLOW-WF1",
        agentiqx_wf1_invoke_url="https://agentiqx.example.test/run/{flow_id}",
        agentiqx_max_retries=1,
        agentiqx_retry_backoff_seconds=0.0,
    )
    defaults.update(overrides)
    return Settings(**defaults)


@pytest.mark.asyncio
async def test_unconfigured_workflow_raises_not_configured() -> None:
    cfg = _settings(agentiqx_wf1_invoke_url="", agentiqx_wf1_flow_id="")
    client = AgentiQXClient(cfg)
    with pytest.raises(AgentiQXNotConfiguredError):
        await client.invoke_workflow("wf1", {"test": True}, run_id="RUN-1")


@pytest.mark.asyncio
async def test_missing_api_key_raises_not_configured() -> None:
    cfg = _settings(agentiqx_api_key="")
    client = AgentiQXClient(cfg)
    with pytest.raises(AgentiQXNotConfiguredError):
        await client.invoke_workflow("wf1", {"test": True}, run_id="RUN-1")


@pytest.mark.asyncio
async def test_invoke_workflow_resolves_flow_id_and_parses_envelope() -> None:
    captured: dict = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        captured["auth"] = request.headers.get("Authorization")
        captured["idem"] = request.headers.get("Idempotency-Key")
        body = json.loads(request.content.decode("utf-8"))
        captured["body"] = body
        return httpx.Response(
            200,
            json={
                "run_id": body["run_id"],
                "workflow_id": "wf1",
                "status": "completed",
                "result": {"opening_balance": "1000.00"},
                "warnings": [],
                "errors": [],
                "execution_metadata": {"execution_id": "EXT-99"},
            },
        )

    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(transport=transport) as http_client:
        client = AgentiQXClient(_settings(), http_client=http_client)
        env, status_code, ext_id = await client.invoke_workflow(
            "wf1",
            {"amount": "100.00"},
            run_id="RUN-001",
            entity_id="BANK-DEMO-001",
            idempotency_key="IDEM-1",
        )

    assert captured["url"] == "https://agentiqx.example.test/run/FLOW-WF1"
    assert captured["auth"] == "Bearer dummy-key-never-real"
    assert captured["idem"] == "IDEM-1"
    assert captured["body"]["run_id"] == "RUN-001"
    assert captured["body"]["flow_id"] == "FLOW-WF1"
    assert status_code == 200
    assert ext_id == "EXT-99"
    assert env.status == "completed"
    assert env.result["opening_balance"] == "1000.00"


@pytest.mark.asyncio
async def test_auth_error_is_not_retried_and_does_not_leak_key() -> None:
    calls = 0

    def handler(_request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(401, text="Unauthorized")

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http_client:
        client = AgentiQXClient(_settings(), http_client=http_client)
        with pytest.raises(AgentiQXAuthError) as exc_info:
            await client.invoke_workflow("wf1", {}, run_id="RUN-401")

    assert calls == 1
    assert "dummy-key-never-real" not in str(exc_info.value)


@pytest.mark.asyncio
async def test_invalid_non_json_response_raises_schema_error() -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, text="<html>not json</html>")

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http_client:
        client = AgentiQXClient(_settings(), http_client=http_client)
        with pytest.raises(AgentiQXInvalidSchemaError):
            await client.invoke_workflow("wf1", {}, run_id="RUN-BADJSON")


@pytest.mark.asyncio
async def test_server_500_retries_and_raises_remote_error() -> None:
    calls = 0

    def handler(_request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(503, text="Service Unavailable")

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http_client:
        client = AgentiQXClient(_settings(agentiqx_max_retries=2), http_client=http_client)
        with pytest.raises(AgentiQXRemoteError):
            await client.invoke_workflow("wf1", {}, run_id="RUN-503")

    assert calls == 3


@pytest.mark.asyncio
async def test_health_check_skips_probe_when_no_health_url() -> None:
    client = AgentiQXClient(_settings(agentiqx_health_url=""))
    result = await client.validate_agentiqx_connection()
    assert result["health_check_performed"] is False
    assert result["reachable"] is None
    assert result["status"] == "configured_no_health_url"


@pytest.mark.asyncio
async def test_langflow_run_parses_fenced_json_and_propagates_inner_error() -> None:
    captured: dict = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["body"] = json.loads(request.content.decode("utf-8"))
        captured["api_key"] = request.headers.get("x-api-key")
        return httpx.Response(
            200,
            json={
                "session_id": "RUN-LF-1",
                "outputs": [
                    {
                        "inputs": {"input_value": "test"},
                        "outputs": [
                            {
                                "results": {
                                    "text": {
                                        "text_key": "text",
                                        "data": {
                                            "text": (
                                                "```json\n"
                                                '{"run_id": null, "workflow_id": "wf1", '
                                                '"status": "error", "result": null, '
                                                '"warnings": [], '
                                                '"errors": ["Expecting value: line 1 column 1 (char 0)"], '
                                                '"metadata": {}}\n'
                                                "```"
                                            )
                                        },
                                    }
                                }
                            }
                        ],
                    }
                ],
            },
        )

    cfg = _settings(
        agentiqx_auth_header="x-api-key",
        agentiqx_auth_scheme="",
        agentiqx_request_format="langflow_run",
        agentiqx_output_type="chat",
    )
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http_client:
        client = AgentiQXClient(cfg, http_client=http_client)
        env, status_code, _ = await client.invoke_workflow("wf1", {"a": 1}, run_id="RUN-LF-1")

    assert status_code == 200
    assert captured["api_key"] == "dummy-key-never-real"
    assert captured["body"]["output_type"] == "chat"
    assert captured["body"]["input_type"] == "text"
    assert captured["body"]["session_id"] == "RUN-LF-1"
    assert env.status == "failed"
    assert env.errors[0].code == "workflow_error"
    assert "Expecting value" in env.errors[0].message

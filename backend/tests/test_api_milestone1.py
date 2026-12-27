from __future__ import annotations

import hashlib
import hmac
import json

import httpx
from fastapi.testclient import TestClient

from app.api.deps import get_agentiqx_client
from app.core.config import Settings
from app.integrations.agentiqx.client import AgentiQXClient


def test_health_and_agentiqx_health_unconfigured(client: TestClient) -> None:
    resp = client.get("/api/v1/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["app_name"] == "LiquidityOS"
    assert body["live_banking_execution_enabled"] is False

    aqx_resp = client.get("/api/v1/integrations/agentiqx/health")
    assert aqx_resp.status_code == 200
    aqx = aqx_resp.json()
    assert aqx["status"] == "not_configured"
    assert aqx["health_check_performed"] is False
    assert len(aqx["workflows"]) == 6


def test_create_analysis_and_execute_unconfigured_workflow_fails_honestly(
    client: TestClient,
) -> None:
    create_resp = client.post(
        "/api/v1/analyses",
        json={"entity_id": "BANK-DEMO-001", "scenario": "normal", "is_synthetic": True},
    )
    assert create_resp.status_code == 201
    run_id = create_resp.json()["run_id"]

    exec_resp = client.post(
        "/api/v1/workflows/wf1/execute",
        json={"run_id": run_id, "entity_id": "BANK-DEMO-001", "payload": {"k": "v"}},
    )
    assert exec_resp.status_code == 200
    exec_body = exec_resp.json()
    assert exec_body["status"] == "not_configured"
    assert exec_body["errors"][0]["code"] == "not_configured"

    results_resp = client.get(f"/api/v1/analyses/{run_id}/results")
    assert results_resp.status_code == 200
    results = results_resp.json()
    assert len(results["executions"]) == 1
    assert results["executions"][0]["status"] == "not_configured"


def test_execute_workflow_with_mock_transport_and_idempotency(
    client: TestClient,
) -> None:
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        req_json = json.loads(request.content.decode("utf-8"))
        return httpx.Response(
            200,
            json={
                "run_id": req_json["run_id"],
                "workflow_id": "wf1",
                "status": "completed",
                "result": {"net_projected_flow": "250.00"},
                "warnings": [],
                "errors": [],
                "execution_metadata": {"execution_id": "EXT-123"},
            },
        )

    configured = Settings(
        agentiqx_base_url="https://agentiqx.example.test",
        agentiqx_api_key="dummy-test-key",
        agentiqx_request_format="envelope",
        agentiqx_wf1_flow_id="WF1-FLOW",
        agentiqx_wf1_invoke_url="https://agentiqx.example.test/invoke/{flow_id}",
    )
    mock_http = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    client.app.dependency_overrides[get_agentiqx_client] = lambda: AgentiQXClient(
        configured, http_client=mock_http
    )

    first = client.post(
        "/api/v1/workflows/wf1/execute",
        json={
            "entity_id": "BANK-DEMO-001",
            "idempotency_key": "IDEM-WF1-001",
            "payload": {"opening_balance": "1000.00"},
        },
    )
    second = client.post(
        "/api/v1/workflows/wf1/execute",
        json={
            "entity_id": "BANK-DEMO-001",
            "idempotency_key": "IDEM-WF1-001",
            "payload": {"opening_balance": "1000.00"},
        },
    )
    assert first.status_code == 200
    assert second.status_code == 200
    assert first.json()["status"] == "completed"
    assert first.json()["execution_id"] == second.json()["execution_id"]
    assert calls == 1


def test_agent_tools_require_service_api_key_and_block_live_execution(
    client: TestClient,
) -> None:
    create_resp = client.post(
        "/api/v1/analyses",
        json={"entity_id": "BANK-DEMO-001", "is_synthetic": True},
    )
    run_id = create_resp.json()["run_id"]

    # Unauthorized without service key
    unauth = client.get(f"/api/v1/agent-tools/analysis-context/{run_id}")
    assert unauth.status_code == 401

    headers = {"X-Service-API-Key": "test-service-key"}
    ctx = client.get(f"/api/v1/agent-tools/analysis-context/{run_id}", headers=headers)
    assert ctx.status_code == 200
    assert ctx.json()["run_id"] == run_id

    evt = client.post(
        "/api/v1/agent-tools/workflow-events",
        headers=headers,
        json={
            "run_id": run_id,
            "workflow_id": "wf1",
            "event_type": "data_quality_checked",
            "message": "No duplicates found",
        },
    )
    assert evt.status_code == 201

    sim = client.post(
        "/api/v1/agent-tools/treasury-actions/simulate",
        headers=headers,
        json={
            "run_id": run_id,
            "entity_id": "BANK-DEMO-001",
            "action_type": "interbank_repo_draw",
            "summary": "Simulated funding draw",
        },
    )
    assert sim.status_code == 201
    assert sim.json()["simulation_only"] is True
    assert sim.json()["live_execution_blocked"] is True


def test_webhook_verifies_signature_and_updates_execution(client: TestClient) -> None:
    exec_resp = client.post(
        "/api/v1/workflows/wf2/execute",
        json={"entity_id": "BANK-DEMO-001", "payload": {}},
    )
    exec_data = exec_resp.json()
    webhook_body = json.dumps(
        {
            "run_id": exec_data["run_id"],
            "execution_id": exec_data["execution_id"],
            "external_execution_id": "EXT-WH-1",
            "status": "completed",
            "result": {"stress_level": "normal"},
        }
    ).encode("utf-8")

    bad = client.post(
        "/api/v1/webhooks/agentiqx/wf2",
        content=webhook_body,
        headers={"Content-Type": "application/json", "X-AgentiQX-Signature": "bad"},
    )
    assert bad.status_code == 401

    sig = hmac.new(b"test-webhook-secret", webhook_body, hashlib.sha256).hexdigest()
    good = client.post(
        "/api/v1/webhooks/agentiqx/wf2",
        content=webhook_body,
        headers={
            "Content-Type": "application/json",
            "X-AgentiQX-Signature": f"sha256={sig}",
        },
    )
    assert good.status_code == 200

    check = client.get(f"/api/v1/workflows/wf2/executions/{exec_data['execution_id']}")
    assert check.status_code == 200
    assert check.json()["status"] == "completed"
    assert check.json()["result_payload"]["stress_level"] == "normal"

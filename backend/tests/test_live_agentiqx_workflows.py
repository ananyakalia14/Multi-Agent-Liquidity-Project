from __future__ import annotations

import os
from decimal import Decimal
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.core.config import get_settings
from app.db.models import AnalysisRun, AuditLog, WorkflowExecution
from app.db.session import SessionLocal
from app.main import create_app


def _wf_configured(wf_key: str) -> bool:
    settings = get_settings()
    invoke_url = os.getenv(
        f"AGENTIQX_{wf_key.upper()}_INVOKE_URL",
        getattr(settings, f"agentiqx_{wf_key}_invoke_url"),
    ).strip()
    flow_id = os.getenv(
        f"AGENTIQX_{wf_key.upper()}_FLOW_ID",
        getattr(settings, f"agentiqx_{wf_key}_flow_id"),
    ).strip()
    api_key = os.getenv("AGENTIQX_API_KEY", settings.agentiqx_api_key).strip()
    if not (invoke_url and api_key):
        return False
    if "{flow_id}" in invoke_url and not flow_id:
        return False
    return True


def _assert_persisted_and_idempotent(
    client: TestClient,
    request_body: dict,
    workflow_key: str,
    exec_body: dict,
) -> None:
    execution_id = exec_body["execution_id"]
    run_id = exec_body["run_id"]
    idem_key = request_body["idempotency_key"]

    # Repeated request must return the exact same execution_id
    repeat_resp = client.post(f"/api/v1/workflows/{workflow_key}/execute", json=request_body)
    assert repeat_resp.status_code == 200, repeat_resp.text
    assert repeat_resp.json()["execution_id"] == execution_id

    with SessionLocal() as db:
        run = db.get(AnalysisRun, run_id)
        execution = db.get(WorkflowExecution, execution_id)
        same_idem = (
            db.execute(
                select(WorkflowExecution).where(
                    WorkflowExecution.idempotency_key == idem_key
                )
            )
            .scalars()
            .all()
        )
        audits = (
            db.execute(select(AuditLog).where(AuditLog.run_id == run_id))
            .scalars()
            .all()
        )
        assert run is not None
        assert execution is not None
        assert execution.invoke_url_configured is True
        assert execution.http_status_code == 200
        assert execution.status == "completed"
        assert execution.result_payload is not None
        assert len(same_idem) == 1
        assert len(audits) >= 2


@pytest.mark.integration
@pytest.mark.skipif(not _wf_configured("wf2"), reason="WF2 AgentiQX config missing.")
def test_live_agentiqx_wf2_contract() -> None:
    request_body = {
        "run_id": f"RUN-WF2-GATE-{uuid4().hex[:8].upper()}",
        "entity_id": "BANK-DEMO-001",
        "idempotency_key": f"GATE-WF2-{uuid4().hex[:10].upper()}",
        "is_synthetic": True,
        "payload": {
            "projected_closing_balance": "110000000.00",
            "stress_outflow": "40000000.00",
            "minimum_buffer": "80000000.00",
            "moderate_buffer": "95000000.00",
        },
    }
    app = create_app()
    with TestClient(app) as client:
        resp = client.post("/api/v1/workflows/wf2/execute", json=request_body)
        assert resp.status_code == 200, resp.text
        body = resp.json()
        print("\nWF2_EXEC_RESPONSE:", body)
        assert body["status"] == "completed", body
        result = body["result"]
        assert Decimal(str(result["stressed_balance"])) == Decimal("70000000.00")
        assert Decimal(str(result["shortfall"])) == Decimal("10000000.00")
        assert result["risk_level"] == "high"
        assert result["trigger_wf3"] is True
        _assert_persisted_and_idempotent(client, request_body, "wf2", body)


@pytest.mark.integration
@pytest.mark.skipif(not _wf_configured("wf3"), reason="WF3 AgentiQX config missing.")
def test_live_agentiqx_wf3_contract() -> None:
    request_body = {
        "run_id": f"RUN-WF3-GATE-{uuid4().hex[:8].upper()}",
        "entity_id": "BANK-DEMO-001",
        "idempotency_key": f"GATE-WF3-{uuid4().hex[:10].upper()}",
        "is_synthetic": True,
        "payload": {
            "shortfall": "10000000.00",
            "sources": [
                {"source_id": "SRC-B", "capacity": "8000000.00", "unit_cost": "0.06"},
                {"source_id": "SRC-A", "capacity": "6000000.00", "unit_cost": "0.04"},
            ],
        },
    }
    app = create_app()
    with TestClient(app) as client:
        resp = client.post("/api/v1/workflows/wf3/execute", json=request_body)
        assert resp.status_code == 200, resp.text
        body = resp.json()
        print("\nWF3_EXEC_RESPONSE:", body)
        assert body["status"] == "completed", body
        result = body["result"]
        alloc = result["allocation"]
        assert len(alloc) == 2
        assert alloc[0]["source_id"] == "SRC-A"
        assert Decimal(str(alloc[0]["amount"])) == Decimal("6000000.00")
        assert alloc[1]["source_id"] == "SRC-B"
        assert Decimal(str(alloc[1]["amount"])) == Decimal("4000000.00")
        assert Decimal(str(result["total_cost"])) == Decimal("480000.00")
        assert Decimal(str(result["unmet"])) == Decimal("0")
        assert result["feasible"] is True
        assert result["escalate"] is False
        assert result["simulation_only"] is True
        assert result["approval_required"] is True
        _assert_persisted_and_idempotent(client, request_body, "wf3", body)


@pytest.mark.integration
@pytest.mark.skipif(not _wf_configured("wf4"), reason="WF4 AgentiQX config missing.")
@pytest.mark.parametrize(
    ("decision", "expected_state", "extra_fields"),
    [
        ("pending", "pending_approval", {}),
        (
            "approved",
            "simulated",
            {"approval_ref": "APR-SYN-001", "approved_by": "demo_treasury_approver"},
        ),
        ("rejected", "rejected", {}),
    ],
)
def test_live_agentiqx_wf4_contract(
    decision: str,
    expected_state: str,
    extra_fields: dict,
) -> None:
    request_body = {
        "run_id": f"RUN-WF4-{decision.upper()}-{uuid4().hex[:6].upper()}",
        "entity_id": "BANK-DEMO-001",
        "idempotency_key": f"GATE-WF4-{decision.upper()}-{uuid4().hex[:8].upper()}",
        "is_synthetic": True,
        "payload": {
            "decision": decision,
            **extra_fields,
            "allocation": [
                {"source_id": "SRC-A", "amount": "6000000.00"},
                {"source_id": "SRC-B", "amount": "4000000.00"},
            ],
        },
    }
    app = create_app()
    with TestClient(app) as client:
        resp = client.post("/api/v1/workflows/wf4/execute", json=request_body)
        assert resp.status_code == 200, resp.text
        body = resp.json()
        print(f"\nWF4_{decision.upper()}_EXEC_RESPONSE:", body)
        assert body["status"] == "completed", body
        result = body["result"]
        assert result["state"] == expected_state
        assert result["simulation_only"] is True
        assert result["approval_verified"] is False
        assert result["live_execution_permitted"] is False
        _assert_persisted_and_idempotent(client, request_body, "wf4", body)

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


def _agentiqx_wf1_is_configured() -> bool:
    settings = get_settings()
    invoke_url = os.getenv("AGENTIQX_WF1_INVOKE_URL", settings.agentiqx_wf1_invoke_url).strip()
    flow_id = os.getenv("AGENTIQX_WF1_FLOW_ID", settings.agentiqx_wf1_flow_id).strip()
    api_key = os.getenv("AGENTIQX_API_KEY", settings.agentiqx_api_key).strip()
    if not (invoke_url and api_key):
        return False
    if "{flow_id}" in invoke_url and not flow_id:
        return False
    return True


@pytest.mark.integration
@pytest.mark.skipif(
    not _agentiqx_wf1_is_configured(),
    reason=(
        "Live AgentiQX WF1 integration gate is blocked: set AGENTIQX_WF1_INVOKE_URL, "
        "AGENTIQX_WF1_FLOW_ID (when URL uses {flow_id}), and AGENTIQX_API_KEY in local .env."
    ),
)
def test_live_agentiqx_wf1_end_to_end_persisted_in_postgres() -> None:
    """Invoke the real saved AgentiQX WF1 workflow via FastAPI and verify PostgreSQL persistence."""
    idempotency_key = f"GATE-WF1-{uuid4().hex[:10].upper()}"
    run_id = "RUN-WF1-TEST-001"
    entity_id = "BANK-DEMO-001"
    payload = {
        "opening_balance": "100000000.00",
        "expected_inflows": "25000000.00",
        "expected_outflows": "15000000.00",
    }

    app = create_app()
    with TestClient(app) as client:
        # 1. Verify PostgreSQL-backed health
        health = client.get("/api/v1/health")
        assert health.status_code == 200
        assert health.json()["database_status"] == "connected"

        # 2. Invoke the real AgentiQX WF1 workflow through FastAPI
        request_body = {
            "run_id": run_id,
            "entity_id": entity_id,
            "idempotency_key": idempotency_key,
            "is_synthetic": True,
            "payload": payload,
        }
        exec_resp = client.post("/api/v1/workflows/wf1/execute", json=request_body)
        assert exec_resp.status_code == 200, exec_resp.text
        exec_body = exec_resp.json()
        print("\nWF1_EXEC_RESPONSE:", exec_body)

        assert exec_body["status"] == "completed", (
            f"Real AgentiQX WF1 invocation did not complete: {exec_body}"
        )
        result = exec_body["result"]
        assert result, "Expected non-empty result JSON from AgentiQX WF1."
        assert Decimal(str(result["net_projected_flow"])) == Decimal("10000000.00"), result
        assert Decimal(str(result["projected_closing_balance"])) == Decimal("110000000.00"), result

        execution_id = exec_body["execution_id"]

        # 3. Verify idempotency: repeated request must return same execution_id
        repeat_resp = client.post("/api/v1/workflows/wf1/execute", json=request_body)
        assert repeat_resp.status_code == 200, repeat_resp.text
        assert repeat_resp.json()["execution_id"] == execution_id

        # 4. Verify API retrieval matches persisted execution
        results_resp = client.get(f"/api/v1/analyses/{run_id}/results")
        assert results_resp.status_code == 200
        results_body = results_resp.json()
        assert any(
            e["execution_id"] == execution_id and e["status"] == "completed"
            for e in results_body["executions"]
        )

    # 5. Verify directly in PostgreSQL (including no duplicate for idempotency_key)
    with SessionLocal() as db:
        run = db.get(AnalysisRun, run_id)
        execution = db.get(WorkflowExecution, execution_id)
        same_idem = (
            db.execute(
                select(WorkflowExecution).where(
                    WorkflowExecution.idempotency_key == idempotency_key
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

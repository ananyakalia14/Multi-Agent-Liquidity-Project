from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.optimisation.bridge import build_wf2_to_wf3_payload
from app.optimisation.funding_solver import (
    FundingOption,
    solve_constrained_milp,
    solve_greedy_baseline,
)
from app.scripts.seed_synthetic_data import seed_dataset
from app.services.synthetic_data import generate_synthetic_dataset


def test_greedy_vs_milp_min_draw_collateral_currency_and_infeasibility() -> None:
    options = [
        FundingOption(
            source_id="SRC-CHEAP-MIN",
            capacity=Decimal("10000000.00"),
            unit_cost=Decimal("0.030000"),
            min_draw_amount=Decimal("8000000.00"),
            requires_collateral=True,
            eligible_collateral_value=Decimal("5000000.00"),  # < min_draw -> excluded!
        ),
        FundingOption(
            source_id="SRC-REPO",
            capacity=Decimal("15000000.00"),
            unit_cost=Decimal("0.045000"),
            requires_collateral=True,
            eligible_collateral_value=Decimal("9000000.00"),  # haircut-capped to 9M
            counterparty="CP-A",
            counterparty_limit=Decimal("12000000.00"),
        ),
        FundingOption(
            source_id="SRC-IB",
            capacity=Decimal("10000000.00"),
            unit_cost=Decimal("0.060000"),
            requires_collateral=False,
        ),
        FundingOption(
            source_id="SRC-EUR",
            capacity=Decimal("20000000.00"),
            unit_cost=Decimal("0.020000"),
            currency="EUR",
        ),
    ]

    greedy = solve_greedy_baseline(required_funding=Decimal("12000000.00"), options=options)
    milp = solve_constrained_milp(required_funding=Decimal("12000000.00"), options=options)

    assert greedy.feasible is True
    assert milp.feasible is True
    # MILP enforces collateral cap (9M on SRC-REPO) + excludes EUR + excludes SRC-CHEAP-MIN
    by_id = {a["source_id"]: Decimal(a["amount"]) for a in milp.allocations}
    assert "SRC-EUR" not in by_id
    assert "SRC-CHEAP-MIN" not in by_id
    assert by_id["SRC-REPO"] == Decimal("9000000.00")
    assert by_id["SRC-IB"] == Decimal("3000000.00")
    assert milp.collateral_constraints_status == "evaluated"

    # Infeasibility explicitly reported & escalated
    infeasible = solve_constrained_milp(required_funding=Decimal("50000000.00"), options=options)
    assert infeasible.feasible is False
    assert infeasible.escalation_required is True
    assert infeasible.unmet_requirement == Decimal("31000000.00")


def test_governance_rbac_sod_approvals_idempotency_and_bridge(
    client: TestClient,
    db_session: Session,
    test_settings: Settings,
) -> None:
    # Ensure JWT secret is configured for the test client
    test_settings.jwt_secret_key = "test-phase5-jwt-secret-key"
    client.app.dependency_overrides[get_settings] = lambda: test_settings

    ds = generate_synthetic_dataset(seed=42, history_days=30)
    seed_dataset(db_session, ds)

    # 1. WF2 -> WF3 backend bridge
    bridge = build_wf2_to_wf3_payload(
        db=db_session,
        run_id="RUN-BRIDGE-1",
        entity_id="BANK-DEMO-001",
        wf2_result={"shortfall": "10000000.00", "trigger_wf3": True},
    )
    assert bridge["payload"]["shortfall"] == "10000000.00"
    assert len(bridge["payload"]["sources"]) == 3

    # 2. Optimise & create approval request
    opt_resp = client.post(
        "/api/v1/funding/optimise",
        json={
            "entity_id": "BANK-DEMO-001",
            "required_funding": "10000000.00",
            "create_approval_request": True,
            "requested_by": "alice_analyst",
        },
    )
    assert opt_resp.status_code == 201, opt_resp.text
    opt_body = opt_resp.json()
    strategy_id = opt_body["strategy_id"]
    approval_id = opt_body["approval_id"]
    assert opt_body["optimised"]["feasible"] is True
    assert client.get(f"/api/v1/funding/strategies/{strategy_id}").status_code == 200
    assert len(client.get(f"/api/v1/funding/strategies/{strategy_id}/alternatives").json()) >= 1

    # Helper to mint tokens
    def tok(username: str, role: str) -> dict[str, str]:
        r = client.post("/api/v1/auth/token", json={"username": username, "role": role})
        assert r.status_code == 200
        return {"Authorization": f"Bearer {r.json()['access_token']}"}

    analyst_hdr = tok("alice_analyst", "treasury_analyst")
    auditor_hdr = tok("bob_auditor", "auditor")
    self_approver_hdr = tok("alice_analyst", "treasury_approver")
    approver_hdr = tok("carol_approver", "treasury_approver")

    # 3. RBAC: analyst & auditor cannot approve
    assert client.post(
        f"/api/v1/approvals/{approval_id}/decision",
        headers=analyst_hdr,
        json={"decision": "approved"},
    ).status_code == 403
    assert client.post(
        f"/api/v1/approvals/{approval_id}/decision",
        headers=auditor_hdr,
        json={"decision": "approved"},
    ).status_code == 403

    # 4. Separation of duties: requester cannot approve own request
    assert client.post(
        f"/api/v1/approvals/{approval_id}/decision",
        headers=self_approver_hdr,
        json={"decision": "approved"},
    ).status_code == 403

    # 5. Cannot simulate before approval
    assert client.post(
        "/api/v1/treasury/actions/simulate",
        headers=analyst_hdr,
        json={"approval_id": approval_id},
    ).status_code == 409

    # 6. Authorized approver approves
    apr_resp = client.post(
        f"/api/v1/approvals/{approval_id}/decision",
        headers=approver_hdr,
        json={"decision": "approved", "decision_notes": "Within risk limits"},
    )
    assert apr_resp.status_code == 200, apr_resp.text
    assert apr_resp.json()["decided_by"] == "carol_approver"
    assert apr_resp.json()["approval_verified"] is True

    # 7. Duplicate decision rejected with 409
    assert client.post(
        f"/api/v1/approvals/{approval_id}/decision",
        headers=approver_hdr,
        json={"decision": "rejected"},
    ).status_code == 409

    # 8. Simulate twice -> idempotent, simulation_only=True, live_execution_permitted=False
    sim1 = client.post(
        "/api/v1/treasury/actions/simulate",
        headers=analyst_hdr,
        json={"approval_id": approval_id},
    )
    sim2 = client.post(
        "/api/v1/treasury/actions/simulate",
        headers=analyst_hdr,
        json={"approval_id": approval_id},
    )
    assert sim1.status_code == 201 and sim2.status_code == 201
    assert sim1.json()["action_id"] == sim2.json()["action_id"]
    assert sim2.json()["idempotent_replay"] is True
    assert sim1.json()["simulation_only"] is True
    assert sim1.json()["live_execution_permitted"] is False

    # 9. Rejection blocks simulation
    opt_rej = client.post(
        "/api/v1/funding/optimise",
        json={
            "entity_id": "BANK-DEMO-001",
            "required_funding": "5000000.00",
            "create_approval_request": True,
            "requested_by": "alice_analyst",
        },
    ).json()
    rej_id = opt_rej["approval_id"]
    assert client.post(
        f"/api/v1/approvals/{rej_id}/decision",
        headers=approver_hdr,
        json={"decision": "rejected"},
    ).status_code == 200
    assert client.post(
        "/api/v1/treasury/actions/simulate",
        headers=analyst_hdr,
        json={"approval_id": rej_id},
    ).status_code == 409

    # 10. Audit trail recorded
    audits = client.get(f"/api/v1/audit-logs?run_id={opt_body['run_id']}").json()
    event_types = {a["event_type"] for a in audits}
    assert "funding_optimisation_completed" in event_types
    assert "approval_approved" in event_types
    assert "treasury_action_simulated" in event_types


def test_agent_blueprints_json_contract() -> None:
    path = Path(__file__).resolve().parents[2] / "agentiqx_components" / "agents" / "agent_definitions.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["_meta"]["status"] == "blueprint_not_yet_deployed_to_agentiqx_canvases"
    wf_keys = {a["workflow_key"] for a in data["agents"]}
    assert wf_keys == {"wf1", "wf2", "wf3", "wf4"}

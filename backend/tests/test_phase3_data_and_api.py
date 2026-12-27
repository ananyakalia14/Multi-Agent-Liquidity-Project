from __future__ import annotations

from decimal import Decimal

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.db.models import (
    ApprovalRequest,
    BankAccount,
    CollateralRecord,
    FinancialTransaction,
    FundingSource,
    FundingStrategy,
    LiquidityPosition,
    StressAssessment,
    TreasuryAction,
)
from app.scripts.seed_synthetic_data import seed_dataset
from app.services.synthetic_data import generate_synthetic_dataset


def test_synthetic_data_is_reproducible_and_mathematically_consistent() -> None:
    ds1 = generate_synthetic_dataset(seed=42, history_days=90)
    ds2 = generate_synthetic_dataset(seed=42, history_days=90)

    assert len(ds1.entities) == 1
    assert len(ds1.bank_accounts) == 3
    assert len(ds1.funding_sources) == 3
    assert len(ds1.collateral_records) == 3
    assert len(ds1.liquidity_positions) == 90
    assert len(ds1.financial_transactions) == 360
    assert len(ds1.scenarios) == 8

    # Identical deterministic outputs for same seed
    assert ds1.financial_transactions[0]["amount"] == ds2.financial_transactions[0]["amount"]
    assert ds1.liquidity_positions[-1]["closing_balance"] == ds2.liquidity_positions[-1]["closing_balance"]

    # Collateral haircut arithmetic
    for col in ds1.collateral_records:
        assert col["is_synthetic"] is True
        expected = (col["market_value"] * (Decimal("1") - col["haircut_pct"] / Decimal("100"))).quantize(
            Decimal("0.01")
        )
        assert col["eligible_value"] == expected

    # Daily liquidity position continuity & arithmetic
    prev_closing = None
    for pos in ds1.liquidity_positions:
        assert pos["is_synthetic"] is True
        assert pos["net_flow"] == pos["total_inflows"] - pos["total_outflows"]
        assert pos["closing_balance"] == pos["opening_balance"] + pos["net_flow"]
        if prev_closing is not None:
            assert pos["opening_balance"] == prev_closing
        prev_closing = pos["closing_balance"]

    # All 8 scenarios match documented expected outcomes
    by_id = {s["scenario_id"]: s for s in ds1.scenarios}
    assert set(by_id.keys()) == {
        "normal_liquidity",
        "withdrawal_spike",
        "delayed_inflows",
        "increased_settlement_obligations",
        "funding_source_unavailable",
        "insufficient_funding",
        "approval_rejected",
        "approval_granted",
    }
    for s in ds1.scenarios:
        assert s["computed_risk_level"] == s["expected_risk_level"], s["scenario_id"]
        assert s["computed_trigger_wf3"] == s["expected_trigger_wf3"], s["scenario_id"]
        assert s["computed_feasible"] == s["expected_feasible"], s["scenario_id"]


def test_seed_is_idempotent_and_phase3_endpoints_work(
    client: TestClient,
    db_session: Session,
) -> None:
    ds = generate_synthetic_dataset(seed=42, history_days=30)
    first_counts = seed_dataset(db_session, ds)
    second_counts = seed_dataset(db_session, ds)

    assert first_counts["bank_accounts"] == 3
    assert first_counts["funding_sources"] == 3
    assert first_counts["liquidity_positions"] == 30
    assert first_counts["financial_transactions"] == 120
    assert all(v == 0 for v in second_counts.values())

    # Safety invariant on seeded treasury actions
    actions = db_session.query(TreasuryAction).all()
    assert len(actions) == 7
    assert all(a.simulation_only is True and a.live_execution_permitted is False for a in actions)

    # Verify all Phase 3 FastAPI endpoints
    assert client.get("/api/v1/entities").status_code == 200
    assert len(client.get("/api/v1/entities/BANK-DEMO-001/accounts").json()) == 3
    assert len(client.get("/api/v1/entities/BANK-DEMO-001/transactions?limit=50").json()) == 50
    assert len(client.get("/api/v1/entities/BANK-DEMO-001/liquidity-positions").json()) == 30
    assert len(client.get("/api/v1/entities/BANK-DEMO-001/funding-sources").json()) == 3
    assert len(client.get("/api/v1/entities/BANK-DEMO-001/collateral").json()) == 3
    assert client.get("/api/v1/forecasts").status_code == 200
    assert len(client.get("/api/v1/stress-assessments").json()) == 8
    assert len(client.get("/api/v1/funding-strategies").json()) == 7
    assert len(client.get("/api/v1/approvals").json()) == 7
    assert len(client.get("/api/v1/treasury-actions").json()) == 7

    # Agent HTTP tool now serves real funding sources from DB
    headers = {"X-Service-API-Key": "test-service-key"}
    tool_resp = client.get("/api/v1/agent-tools/funding-sources/BANK-DEMO-001", headers=headers)
    assert tool_resp.status_code == 200
    assert tool_resp.json()["data_status"] == "ok"
    assert len(tool_resp.json()["sources"]) == 3

    # Verify model row counts directly
    assert db_session.query(BankAccount).count() == 3
    assert db_session.query(FinancialTransaction).count() == 120
    assert db_session.query(LiquidityPosition).count() == 30
    assert db_session.query(FundingSource).count() == 3
    assert db_session.query(CollateralRecord).count() == 3
    assert db_session.query(StressAssessment).count() == 8
    assert db_session.query(FundingStrategy).count() == 7
    assert db_session.query(ApprovalRequest).count() == 7

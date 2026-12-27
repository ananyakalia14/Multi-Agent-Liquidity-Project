from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal

import numpy as np
import pandas as pd
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.db.models import BankAccount, Entity, FinancialTransaction, LiquidityPosition
from app.ml_engine.arima_model import fit_and_forecast_arima
from app.ml_engine.ets_model import fit_and_forecast_ets
from app.ml_engine.features import build_lag_features
from app.ml_engine.stress_classifier import classify_liquidity_stress
from app.ml_engine.xgboost_model import fit_and_forecast_xgboost
from app.scripts.seed_synthetic_data import seed_dataset
from app.services.synthetic_data import generate_synthetic_dataset


def test_reconciliation_detects_duplicates_currency_variance_and_matching(
    client: TestClient,
    db_session: Session,
) -> None:
    db_session.add(Entity(entity_id="RECON-TEST", name="Recon Bank", base_currency="USD", is_synthetic=True))
    db_session.add(
        BankAccount(
            account_id="ACC-R1",
            entity_id="RECON-TEST",
            account_number="001",
            account_name="Main",
            currency="USD",
            opening_balance=Decimal("1000.00"),
            current_balance=Decimal("1000.00"),
            is_synthetic=True,
        )
    )
    d = date(2026, 12, 26)
    db_session.add_all(
        [
            FinancialTransaction(
                transaction_id="T-1",
                entity_id="RECON-TEST",
                account_id="ACC-R1",
                direction="inflow",
                amount=Decimal("500.00"),
                currency="USD",
                category="receipt",
                counterparty="CP-A",
                value_date=d,
                is_synthetic=True,
            ),
            FinancialTransaction(
                transaction_id="T-2",
                entity_id="RECON-TEST",
                account_id="ACC-R1",
                direction="inflow",
                amount=Decimal("500.00"),
                currency="USD",
                category="receipt",
                counterparty="CP-A",
                value_date=d,
                is_synthetic=True,
            ),
            FinancialTransaction(
                transaction_id="T-3",
                entity_id="RECON-TEST",
                account_id="ACC-R1",
                direction="outflow",
                amount=Decimal("200.00"),
                currency="EUR",
                category="fx",
                counterparty="CP-B",
                value_date=d,
                is_synthetic=True,
            ),
        ]
    )
    db_session.commit()

    resp = client.post(
        "/api/v1/reconciliation/run",
        json={
            "entity_id": "RECON-TEST",
            "as_of_date": "2026-12-26",
            "currency": "USD",
            "observed_closing_balance": "1900.00",
            "expected_transactions": [
                {
                    "transaction_id": "T-1",
                    "account_id": "ACC-R1",
                    "direction": "inflow",
                    "amount": "500.00",
                    "currency": "USD",
                    "value_date": "2026-12-26",
                },
                {
                    "transaction_id": "T-MISSING",
                    "account_id": "ACC-R1",
                    "direction": "outflow",
                    "amount": "100.00",
                    "currency": "USD",
                    "value_date": "2026-12-26",
                },
            ],
        },
    )
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["reconciliation_status"] == "discrepancy_detected"
    assert body["duplicate_transaction_count"] == 1
    assert body["data_quality_metrics"]["currency_inconsistency_count"] == 1
    assert body["matched_transaction_count"] == 1
    assert body["unmatched_transaction_count"] == 1
    assert Decimal(body["projected_closing_balance"]) == Decimal("2000.00")
    assert Decimal(body["reconciliation_variance"]) == Decimal("100.00")

    run_id = body["run_id"]
    assert client.get(f"/api/v1/reconciliation/{run_id}/report").status_code == 200
    assert len(client.get(f"/api/v1/reconciliation/{run_id}/exceptions").json()) >= 4


def test_lag_features_prevent_future_leakage() -> None:
    dates = pd.Series([date(2026, 1, 1) + timedelta(days=i) for i in range(20)])
    vals = pd.Series([float(i * 10) for i in range(20)])
    feats = build_lag_features(vals, dates)

    # Row 10 lag_1 must equal value at index 9 (90.0), NOT index 10 or future.
    assert feats.loc[10, "lag_1"] == 90.0
    assert feats.loc[10, "lag_7"] == 30.0
    assert feats.loc[10, "rolling_mean_7"] == float(np.mean([30, 40, 50, 60, 70, 80, 90]))


def test_candidate_forecast_models_and_stress_classifier() -> None:
    dates = pd.Series([date(2026, 1, 1) + timedelta(days=i) for i in range(60)])
    rng = np.random.default_rng(42)
    series = 100.0 + rng.normal(0.0, 5.0, size=60)

    ets_pred, ets_info = fit_and_forecast_ets(series, 7)
    arima_pred, arima_info = fit_and_forecast_arima(series, 7)
    xgb_pred, xgb_info = fit_and_forecast_xgboost(series, dates, 7)

    assert ets_pred.shape == (7,) and ets_info["seasonal"] is True
    assert arima_pred.shape == (7,) and "order" in arima_info
    assert xgb_pred.shape == (7,) and xgb_info["training_rows"] > 40

    # 4-level hierarchy: critical <= minimum <= moderate
    crit = classify_liquidity_stress(
        entity_id="BANK-DEMO-001",
        projected_closing_balance="100.00",
        stress_outflow="60.00",
        minimum_buffer="70.00",
        moderate_buffer="90.00",
        critical_buffer="50.00",
    )
    assert crit["risk_level"] == "critical"
    assert crit["trigger_wf3"] is True

    # Transparent anomaly escalation from normal -> moderate
    esc = classify_liquidity_stress(
        entity_id="BANK-DEMO-001",
        projected_closing_balance="100.00",
        stress_outflow="5.00",
        minimum_buffer="70.00",
        moderate_buffer="90.00",
        anomaly_count=6,
        escalate_on_anomaly_threshold=5,
    )
    assert esc["base_risk_level"] == "normal"
    assert esc["risk_level"] == "moderate"
    assert esc["anomaly_escalated"] is True
    assert esc["trigger_wf3"] is False


def test_ml_forecast_anomaly_and_stress_endpoints(
    client: TestClient,
    db_session: Session,
) -> None:
    ds = generate_synthetic_dataset(seed=42, history_days=90)
    seed_dataset(db_session, ds)

    f_resp = client.post(
        "/api/v1/ml/forecast",
        json={"entity_id": "BANK-DEMO-001", "horizon_days": 7},
    )
    assert f_resp.status_code == 201, f_resp.text
    f_body = f_resp.json()
    assert f_body["forecast_horizon"] == 7
    assert len(f_body["forecasts"]) == 7
    assert f_body["selected_model"]["inflows"] in ("naive_baseline", "ets", "arima", "xgboost")

    f_run = f_body["run_id"]
    assert client.get(f"/api/v1/ml/forecast/{f_run}").status_code == 200
    assert client.get(f"/api/v1/ml/forecast/{f_run}/metrics").status_code == 200

    a_resp = client.post(
        "/api/v1/ml/anomalies/detect",
        json={"entity_id": "BANK-DEMO-001", "contamination": 0.05},
    )
    assert a_resp.status_code == 201, a_resp.text
    a_body = a_resp.json()
    assert a_body["anomaly_count"] >= 3
    assert len(client.get(f"/api/v1/ml/anomalies/{a_body['run_id']}").json()) == a_body["anomaly_count"]

    s_resp = client.post(
        "/api/v1/stress/assess",
        json={
            "entity_id": "BANK-DEMO-001",
            "projected_closing_balance": "110000000.00",
            "stress_outflow": "40000000.00",
            "minimum_buffer": "80000000.00",
            "moderate_buffer": "95000000.00",
            "critical_buffer": "60000000.00",
        },
    )
    assert s_resp.status_code == 201, s_resp.text
    assert s_resp.json()["risk_level"] == "high"
    assert client.get(f"/api/v1/stress/{s_resp.json()['run_id']}").status_code == 200

    models = client.get("/api/v1/models").json()
    assert len(models) >= 3
    assert client.get("/api/v1/models/inflow_forecaster/metrics").status_code == 200

    # Insufficient history returns honest 422
    bad = client.post("/api/v1/ml/forecast", json={"entity_id": "NO-HISTORY-ENTITY", "horizon_days": 7})
    assert bad.status_code == 422

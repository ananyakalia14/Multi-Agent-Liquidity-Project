from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import ROUND_HALF_UP, Decimal
from typing import Any
from uuid import uuid4

import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import (
    AnalysisRun,
    AnomalyRecord,
    ForecastResult,
    ModelVersion,
    StressAssessment,
)
from app.ml_engine.anomaly_detection import detect_anomalies
from app.ml_engine.forecasting import evaluate_and_select_model
from app.ml_engine.preprocessing import load_daily_liquidity_frame
from app.ml_engine.stress_classifier import classify_liquidity_stress
from app.services.orchestrator import ensure_entity, record_audit_event

TWO_DP = Decimal("0.01")


def _q(val: float | Decimal | str) -> Decimal:
    return Decimal(str(round(float(val), 2))).quantize(TWO_DP, rounding=ROUND_HALF_UP)


def _get_or_create_model_version(
    db: Session,
    *,
    model_name: str,
    model_type: str,
    version_tag: str,
    algorithm: str,
    metrics: dict[str, Any],
    metadata: dict[str, Any],
) -> ModelVersion:
    existing = (
        db.execute(
            select(ModelVersion).where(
                ModelVersion.model_name == model_name,
                ModelVersion.version_tag == version_tag,
            )
        )
        .scalars()
        .first()
    )
    if existing is not None:
        existing.metrics_json = metrics
        existing.metadata_json = metadata
        db.flush()
        return existing

    mv = ModelVersion(
        model_name=model_name,
        model_type=model_type,
        version_tag=version_tag,
        algorithm=algorithm,
        is_active=True,
        metrics_json=metrics,
        metadata_json=metadata,
    )
    db.add(mv)
    db.flush()
    return mv


def _ensure_run(db: Session, run_id: str, entity_id: str, scenario: str, is_synthetic: bool) -> AnalysisRun:
    ensure_entity(db, entity_id, is_synthetic=is_synthetic)
    run = db.get(AnalysisRun, run_id)
    if run is None:
        run = AnalysisRun(
            run_id=run_id,
            entity_id=entity_id,
            status="running",
            orchestration_mode="backend",
            scenario=scenario,
            is_synthetic=is_synthetic,
            input_payload={},
        )
        db.add(run)
        db.flush()
    return run


def run_forecast_pipeline(
    db: Session,
    *,
    entity_id: str,
    horizon_days: int = 7,
    run_id: str | None = None,
    minimum_buffer: Decimal = Decimal("80000000.00"),
    is_synthetic: bool = True,
) -> dict[str, Any]:
    """Train/evaluate ETS, ARIMA, XGBoost vs naive baseline and persist forecasts."""
    run_id = run_id or f"RUN-FCT-{uuid4().hex[:10].upper()}"
    df = load_daily_liquidity_frame(db, entity_id, min_observations=30)
    run = _ensure_run(db, run_id, entity_id, "ml_forecast", is_synthetic)

    in_model, in_preds, in_eval = evaluate_and_select_model(
        df["inflows"].values, df["date"], horizon_days
    )
    out_model, out_preds, out_eval = evaluate_and_select_model(
        df["outflows"].values, df["date"], horizon_days
    )

    version_tag = f"h{horizon_days}-{datetime.now(timezone.utc).strftime('%Y%m%d%H%M')}"
    in_mv = _get_or_create_model_version(
        db,
        model_name="inflow_forecaster",
        model_type="time_series_forecast",
        version_tag=f"{in_model}-{version_tag}",
        algorithm=in_model,
        metrics=in_eval,
        metadata={
            "entity_id": entity_id,
            "horizon_days": horizon_days,
            "training_start": str(df["date"].iloc[0].date()),
            "training_end": str(df["date"].iloc[-1].date()),
            "is_synthetic": bool(df["is_synthetic"].all()),
        },
    )
    out_mv = _get_or_create_model_version(
        db,
        model_name="outflow_forecaster",
        model_type="time_series_forecast",
        version_tag=f"{out_model}-{version_tag}",
        algorithm=out_model,
        metrics=out_eval,
        metadata={
            "entity_id": entity_id,
            "horizon_days": horizon_days,
            "training_start": str(df["date"].iloc[0].date()),
            "training_end": str(df["date"].iloc[-1].date()),
            "is_synthetic": bool(df["is_synthetic"].all()),
        },
    )

    last_date = df["date"].iloc[-1].date()
    running_balance = _q(df["closing_balance"].iloc[-1])
    currency = str(df["currency"].iloc[-1])
    rows_out: list[dict[str, Any]] = []
    max_gap = Decimal("0.00")

    for step in range(1, horizon_days + 1):
        f_date = last_date + timedelta(days=step)
        pred_in = _q(in_preds[step - 1])
        pred_out = _q(out_preds[step - 1])
        running_balance = _q(running_balance + pred_in - pred_out)
        gap = _q(max(Decimal("0.00"), minimum_buffer - running_balance))
        if gap > max_gap:
            max_gap = gap

        rec = ForecastResult(
            run_id=run_id,
            entity_id=entity_id,
            model_version_id=in_mv.model_version_id,
            forecast_date=f_date,
            horizon_day=step,
            currency=currency,
            predicted_inflows=pred_in,
            predicted_outflows=pred_out,
            predicted_balance=running_balance,
            predicted_liquidity_gap=gap,
            metadata_json={
                "inflow_model": in_model,
                "outflow_model": out_model,
                "inflow_model_version_id": in_mv.model_version_id,
                "outflow_model_version_id": out_mv.model_version_id,
                "synthetic_data": bool(df["is_synthetic"].all()),
            },
            is_synthetic=bool(df["is_synthetic"].all()),
        )
        db.add(rec)
        rows_out.append(
            {
                "forecast_date": str(f_date),
                "horizon_day": step,
                "currency": currency,
                "predicted_inflows": str(pred_in),
                "predicted_outflows": str(pred_out),
                "predicted_balance": str(running_balance),
                "predicted_liquidity_gap": str(gap),
            }
        )

    warnings = []
    if len(df) < 120:
        warnings.append(
            f"Dataset has {len(df)} daily observations (synthetic). Longer multi-year history recommended for production seasonality evaluation."
        )
    run.status = "completed"
    record_audit_event(
        db,
        run_id=run_id,
        workflow_id="wf2",
        event_type="ml_forecast_completed",
        actor="ml_engine",
        new_state="completed",
        details={
            "horizon_days": horizon_days,
            "selected_inflow_model": in_model,
            "selected_outflow_model": out_model,
            "max_liquidity_gap": str(max_gap),
        },
    )
    db.commit()

    return {
        "run_id": run_id,
        "entity_id": entity_id,
        "forecast_horizon": horizon_days,
        "selected_model": {"inflows": in_model, "outflows": out_model},
        "model_version": {
            "inflows": in_mv.model_version_id,
            "outflows": out_mv.model_version_id,
        },
        "forecasted_inflows": [r["predicted_inflows"] for r in rows_out],
        "forecasted_outflows": [r["predicted_outflows"] for r in rows_out],
        "projected_balances": [r["predicted_balance"] for r in rows_out],
        "predicted_liquidity_gap": str(max_gap),
        "forecasts": rows_out,
        "evaluation_metrics": {"inflows": in_eval, "outflows": out_eval},
        "warnings": warnings,
        "is_synthetic": bool(df["is_synthetic"].all()),
    }


def run_anomaly_pipeline(
    db: Session,
    *,
    entity_id: str,
    run_id: str | None = None,
    contamination: float = 0.05,
    random_state: int = 42,
    is_synthetic: bool = True,
) -> dict[str, Any]:
    """Run Isolation Forest anomaly detection and persist records to PostgreSQL."""
    run_id = run_id or f"RUN-ANM-{uuid4().hex[:10].upper()}"
    df = load_daily_liquidity_frame(db, entity_id, min_observations=14)
    run = _ensure_run(db, run_id, entity_id, "anomaly_detection", is_synthetic)

    anomalies = detect_anomalies(df, contamination=contamination, random_state=random_state)
    mv = _get_or_create_model_version(
        db,
        model_name="liquidity_anomaly_detector",
        model_type="unsupervised_anomaly_detection",
        version_tag=f"iforest-c{contamination}-s{random_state}",
        algorithm="IsolationForest",
        metrics={"observations": len(df), "anomalies_detected": len(anomalies), "contamination": contamination},
        metadata={"entity_id": entity_id, "random_state": random_state},
    )

    for a in anomalies:
        db.add(
            AnomalyRecord(
                run_id=run_id,
                entity_id=entity_id,
                model_version_id=mv.model_version_id,
                detected_date=a["detected_date"],
                anomaly_type=a["anomaly_type"],
                severity=a["severity"],
                score=a["score"],
                observed_amount=a["observed_amount"],
                currency=a["currency"],
                description=a["description"],
                metadata_json=a["metadata_json"],
                is_synthetic=bool(df["is_synthetic"].all()),
            )
        )

    run.status = "completed"
    record_audit_event(
        db,
        run_id=run_id,
        workflow_id="wf2",
        event_type="ml_anomaly_detection_completed",
        actor="ml_engine",
        new_state="completed",
        details={"anomaly_count": len(anomalies), "contamination": contamination},
    )
    db.commit()

    return {
        "run_id": run_id,
        "entity_id": entity_id,
        "model_version_id": mv.model_version_id,
        "anomaly_count": len(anomalies),
        "anomaly_records": [
            {
                **a,
                "detected_date": str(a["detected_date"]),
                "score": str(a["score"]),
                "observed_amount": str(a["observed_amount"]),
            }
            for a in anomalies
        ],
        "warnings": ["Anomalies indicate statistical outliers, not confirmed fraud."],
    }


def run_stress_assessment_pipeline(
    db: Session,
    *,
    entity_id: str,
    run_id: str | None = None,
    projected_closing_balance: Decimal,
    stress_outflow: Decimal,
    minimum_buffer: Decimal,
    moderate_buffer: Decimal,
    critical_buffer: Decimal | None = None,
    currency: str = "USD",
    anomaly_count: int = 0,
    is_synthetic: bool = True,
) -> dict[str, Any]:
    """Run deterministic stress classification and persist StressAssessment."""
    run_id = run_id or f"RUN-STR-{uuid4().hex[:10].upper()}"
    run = _ensure_run(db, run_id, entity_id, "stress_assessment", is_synthetic)

    result = classify_liquidity_stress(
        entity_id=entity_id,
        projected_closing_balance=projected_closing_balance,
        stress_outflow=stress_outflow,
        minimum_buffer=minimum_buffer,
        moderate_buffer=moderate_buffer,
        critical_buffer=critical_buffer,
        anomaly_count=anomaly_count,
    )
    assessment = StressAssessment(
        run_id=run_id,
        entity_id=entity_id,
        currency=currency.upper(),
        projected_closing_balance=_q(result["projected_closing_balance"]),
        stress_outflow=_q(result["stress_outflow"]),
        minimum_buffer=_q(result["minimum_buffer"]),
        moderate_buffer=_q(result["moderate_buffer"]),
        stressed_balance=_q(result["stressed_balance"]),
        shortfall=_q(result["shortfall"]),
        risk_level=result["risk_level"],
        trigger_wf3=result["trigger_wf3"],
        explanation=f"Deterministic stress classification: {result['risk_level']} (shortfall={result['shortfall']}).",
        metadata_json=result["stress_factors"],
        is_synthetic=is_synthetic,
    )
    db.add(assessment)
    run.status = "completed"
    record_audit_event(
        db,
        run_id=run_id,
        workflow_id="wf2",
        event_type="stress_assessment_completed",
        actor="stress_classifier",
        new_state=result["risk_level"],
        details={"shortfall": result["shortfall"], "trigger_wf3": result["trigger_wf3"]},
    )
    db.commit()
    db.refresh(assessment)
    return {
        "assessment_id": assessment.assessment_id,
        "run_id": run_id,
        "entity_id": entity_id,
        "stress_level": result["risk_level"],
        **result,
    }

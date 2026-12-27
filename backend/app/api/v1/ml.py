from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import AnomalyRecord, ForecastResult, ModelVersion, StressAssessment
from app.db.session import get_db
from app.ml_engine.pipeline import (
    run_anomaly_pipeline,
    run_forecast_pipeline,
    run_stress_assessment_pipeline,
)
from app.ml_engine.preprocessing import InsufficientHistoryError
from app.schemas.ml import AnomalyDetectRequest, ForecastRunRequest, StressAssessRequest

router = APIRouter(tags=["WF2 ML & Stress Intelligence"])


@router.post("/ml/forecast", status_code=status.HTTP_201_CREATED)
def trigger_forecast(
    body: ForecastRunRequest,
    db: Annotated[Session, Depends(get_db)],
) -> dict[str, Any]:
    try:
        return run_forecast_pipeline(
            db,
            entity_id=body.entity_id,
            horizon_days=body.horizon_days,
            run_id=body.run_id,
            minimum_buffer=body.minimum_buffer,
            is_synthetic=body.is_synthetic,
        )
    except InsufficientHistoryError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc


@router.get("/ml/forecast/{run_id}")
def get_forecast_by_run(
    run_id: str,
    db: Annotated[Session, Depends(get_db)],
) -> dict[str, Any]:
    rows = (
        db.execute(
            select(ForecastResult)
            .where(ForecastResult.run_id == run_id)
            .order_by(ForecastResult.forecast_date.asc())
        )
        .scalars()
        .all()
    )
    if not rows:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Forecast results for run_id '{run_id}' not found.",
        )
    return {
        "run_id": run_id,
        "entity_id": rows[0].entity_id,
        "forecast_horizon": len(rows),
        "forecasts": [
            {
                "forecast_date": str(r.forecast_date),
                "horizon_day": r.horizon_day,
                "currency": r.currency,
                "predicted_inflows": str(r.predicted_inflows),
                "predicted_outflows": str(r.predicted_outflows),
                "predicted_balance": str(r.predicted_balance),
                "predicted_liquidity_gap": str(r.predicted_liquidity_gap),
                "metadata": r.metadata_json,
            }
            for r in rows
        ],
    }


@router.get("/ml/forecast/{run_id}/metrics")
def get_forecast_metrics_by_run(
    run_id: str,
    db: Annotated[Session, Depends(get_db)],
) -> dict[str, Any]:
    first = (
        db.execute(select(ForecastResult).where(ForecastResult.run_id == run_id))
        .scalars()
        .first()
    )
    if first is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Forecast metrics for run_id '{run_id}' not found.",
        )
    in_mv_id = first.metadata_json.get("inflow_model_version_id")
    out_mv_id = first.metadata_json.get("outflow_model_version_id")
    in_mv = db.get(ModelVersion, in_mv_id) if in_mv_id else None
    out_mv = db.get(ModelVersion, out_mv_id) if out_mv_id else None
    return {
        "run_id": run_id,
        "entity_id": first.entity_id,
        "inflows": in_mv.metrics_json if in_mv else {},
        "outflows": out_mv.metrics_json if out_mv else {},
    }


@router.post("/ml/anomalies/detect", status_code=status.HTTP_201_CREATED)
def trigger_anomaly_detection(
    body: AnomalyDetectRequest,
    db: Annotated[Session, Depends(get_db)],
) -> dict[str, Any]:
    try:
        return run_anomaly_pipeline(
            db,
            entity_id=body.entity_id,
            run_id=body.run_id,
            contamination=body.contamination,
            random_state=body.random_state,
            is_synthetic=body.is_synthetic,
        )
    except InsufficientHistoryError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc


@router.get("/ml/anomalies")
def list_all_anomalies(
    db: Annotated[Session, Depends(get_db)],
    entity_id: str | None = None,
    limit: int = 100,
) -> list[dict[str, Any]]:
    stmt = select(AnomalyRecord)
    if entity_id:
        stmt = stmt.where(AnomalyRecord.entity_id == entity_id)
    rows = db.execute(stmt.order_by(AnomalyRecord.score.asc()).limit(limit)).scalars().all()
    return [
        {
            "anomaly_id": r.anomaly_id,
            "run_id": r.run_id,
            "entity_id": r.entity_id,
            "detected_date": str(r.detected_date),
            "anomaly_type": r.anomaly_type,
            "severity": r.severity,
            "score": str(r.score) if r.score is not None else None,
            "observed_amount": str(r.observed_amount) if r.observed_amount is not None else None,
            "currency": r.currency,
            "description": r.description,
            "metadata": r.metadata_json,
        }
        for r in rows
    ]


@router.get("/ml/anomalies/{run_id}")
def get_anomalies_by_run(
    run_id: str,
    db: Annotated[Session, Depends(get_db)],
) -> list[dict[str, Any]]:
    rows = (
        db.execute(
            select(AnomalyRecord)
            .where(AnomalyRecord.run_id == run_id)
            .order_by(AnomalyRecord.score.asc())
        )
        .scalars()
        .all()
    )
    return [
        {
            "anomaly_id": r.anomaly_id,
            "run_id": r.run_id,
            "entity_id": r.entity_id,
            "detected_date": str(r.detected_date),
            "anomaly_type": r.anomaly_type,
            "severity": r.severity,
            "score": str(r.score) if r.score is not None else None,
            "observed_amount": str(r.observed_amount) if r.observed_amount is not None else None,
            "currency": r.currency,
            "description": r.description,
            "metadata": r.metadata_json,
        }
        for r in rows
    ]


@router.post("/stress/assess", status_code=status.HTTP_201_CREATED)
def trigger_stress_assessment(
    body: StressAssessRequest,
    db: Annotated[Session, Depends(get_db)],
) -> dict[str, Any]:
    try:
        return run_stress_assessment_pipeline(
            db,
            entity_id=body.entity_id,
            run_id=body.run_id,
            projected_closing_balance=body.projected_closing_balance,
            stress_outflow=body.stress_outflow,
            minimum_buffer=body.minimum_buffer,
            moderate_buffer=body.moderate_buffer,
            critical_buffer=body.critical_buffer,
            currency=body.currency,
            anomaly_count=body.anomaly_count,
            is_synthetic=body.is_synthetic,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc


@router.get("/stress/{run_id}")
def get_stress_by_run(
    run_id: str,
    db: Annotated[Session, Depends(get_db)],
) -> dict[str, Any]:
    row = (
        db.execute(
            select(StressAssessment)
            .where(StressAssessment.run_id == run_id)
            .order_by(StressAssessment.created_at.desc())
        )
        .scalars()
        .first()
    )
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Stress assessment for run_id '{run_id}' not found.",
        )
    return {
        "assessment_id": row.assessment_id,
        "run_id": row.run_id,
        "entity_id": row.entity_id,
        "currency": row.currency,
        "projected_closing_balance": str(row.projected_closing_balance),
        "stress_outflow": str(row.stress_outflow),
        "minimum_buffer": str(row.minimum_buffer),
        "moderate_buffer": str(row.moderate_buffer),
        "stressed_balance": str(row.stressed_balance),
        "shortfall": str(row.shortfall),
        "risk_level": row.risk_level,
        "trigger_wf3": row.trigger_wf3,
        "explanation": row.explanation,
        "metadata": row.metadata_json,
        "is_synthetic": row.is_synthetic,
    }


@router.get("/models")
def list_models(db: Annotated[Session, Depends(get_db)]) -> list[dict[str, Any]]:
    rows = db.execute(select(ModelVersion).order_by(ModelVersion.created_at.desc())).scalars().all()
    return [
        {
            "model_version_id": r.model_version_id,
            "model_name": r.model_name,
            "model_type": r.model_type,
            "version_tag": r.version_tag,
            "algorithm": r.algorithm,
            "is_active": r.is_active,
            "metrics": r.metrics_json,
            "metadata": r.metadata_json,
            "created_at": r.created_at.isoformat(),
        }
        for r in rows
    ]


@router.get("/models/{model_name}/metrics")
def get_model_metrics(
    model_name: str,
    db: Annotated[Session, Depends(get_db)],
) -> list[dict[str, Any]]:
    rows = (
        db.execute(
            select(ModelVersion)
            .where(ModelVersion.model_name == model_name)
            .order_by(ModelVersion.created_at.desc())
        )
        .scalars()
        .all()
    )
    if not rows:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Model '{model_name}' not found.",
        )
    return [
        {
            "model_version_id": r.model_version_id,
            "version_tag": r.version_tag,
            "algorithm": r.algorithm,
            "metrics": r.metrics_json,
            "metadata": r.metadata_json,
            "created_at": r.created_at.isoformat(),
        }
        for r in rows
    ]

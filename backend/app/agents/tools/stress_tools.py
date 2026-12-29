from __future__ import annotations

from decimal import Decimal, InvalidOperation
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.tools.liquidity_tools import EntityScopeError
from app.agents.tools.tool_registry import RegisteredTool, ToolRegistry
from app.db.models import AnomalyRecord, ForecastResult, ModelVersion, StressAssessment
from app.ml_engine.pipeline import (
    run_anomaly_pipeline,
    run_forecast_pipeline,
    run_stress_assessment_pipeline,
)
from app.ml_engine.preprocessing import InsufficientHistoryError


def _parse_decimal_str(raw: Any, *, field_name: str, default: str | None = None) -> str:
    if raw is None or (isinstance(raw, str) and raw.strip().lower() in ("", "none", "null", "default")):
        if default is not None:
            return default
        raise ValueError(f"{field_name} must be a valid finite decimal number.")
    cleaned = str(raw).strip().replace(",", "").replace("$", "")
    try:
        val = Decimal(cleaned)
    except InvalidOperation as exc:
        raise ValueError(f"{field_name}='{raw}' is not a valid decimal number.") from exc
    if not val.is_finite():
        raise ValueError(f"{field_name} must be finite.")
    return str(val.quantize(Decimal("0.01")))


def _optional_lookup_id(value: Any) -> Any:
    """Small tool-calling models may serialize JSON null as a string."""
    if isinstance(value, str):
        value = value.strip()
        if value.lower() in ("", "null", "none", "latest"):
            return None
    return value


class GetByRunOrEntityArgs(BaseModel):
    entity_id: str = Field(..., min_length=1, max_length=128)
    run_id: str | None = Field(
        default=None,
        max_length=128,
        description="Optional filter. Omit or use JSON null for the latest persisted results; never invent an ID.",
    )


    @field_validator("run_id", mode="before")
    @classmethod
    def normalize_run_id(cls, value: Any) -> Any:
        return _optional_lookup_id(value)


class GetStressAssessmentArgs(BaseModel):
    entity_id: str = Field(..., min_length=1, max_length=128)
    assessment_id: str | None = Field(default=None, max_length=128)
    run_id: str | None = Field(
        default=None,
        max_length=128,
        description="Leave null/omitted to retrieve the latest persisted assessment.",
    )


    @field_validator("run_id", "assessment_id", mode="before")
    @classmethod
    def normalize_lookup_id(cls, value: Any) -> Any:
        return _optional_lookup_id(value)


class RunForecastArgs(BaseModel):
    entity_id: str = Field(..., min_length=1, max_length=128)
    horizon_days: Literal[1, 3, 7, 14] = 7
    minimum_buffer: str | None = Field(default="80000000.00")

    @field_validator("minimum_buffer", mode="before")
    @classmethod
    def validate_minimum_buffer(cls, v: Any) -> str:
        parsed = _parse_decimal_str(v, field_name="minimum_buffer", default="80000000.00")
        if Decimal(parsed) < Decimal("0.00"):
            raise ValueError("minimum_buffer must be non-negative.")
        return parsed


class RunAnomalyArgs(BaseModel):
    entity_id: str = Field(..., min_length=1, max_length=128)
    contamination: float = Field(default=0.05, gt=0.0, le=0.5)


class AssessStressArgs(BaseModel):
    entity_id: str = Field(..., min_length=1, max_length=128)
    projected_closing_balance: str
    stress_outflow: str
    minimum_buffer: str
    moderate_buffer: str
    critical_buffer: str | None = None
    currency: str = Field(default="USD", min_length=3, max_length=3)
    anomaly_count: int = Field(default=0, ge=0)

    @field_validator("projected_closing_balance", "stress_outflow", "minimum_buffer", "moderate_buffer", mode="before")
    @classmethod
    def validate_required_decimal(cls, v: Any, info: Any) -> str:
        return _parse_decimal_str(v, field_name=info.field_name)

    @field_validator("critical_buffer", mode="before")
    @classmethod
    def validate_optional_critical(cls, v: Any) -> str | None:
        if v is None or (isinstance(v, str) and v.strip().lower() in ("", "none", "null")):
            return None
        return _parse_decimal_str(v, field_name="critical_buffer")


def _check_entity(requested: str, authorised: str) -> None:
    if requested.strip() != authorised:
        raise EntityScopeError(
            f"Access denied: entity '{requested}' is outside authorised scope '{authorised}'."
        )


def build_stress_tool_registry(
    *,
    db: Session,
    authorised_entity_id: str,
    allow_analytical_execution: bool = False,
) -> ToolRegistry:
    """Build an isolated WF2 ToolRegistry backed strictly by Phase 4 ML & stress services."""
    reg = ToolRegistry()

    def get_liquidity_forecast(entity_id: str, run_id: str | None = None) -> dict[str, Any]:
        _check_entity(entity_id, authorised_entity_id)
        if not run_id:
            latest = (
                db.execute(
                    select(ForecastResult)
                    .where(ForecastResult.entity_id == authorised_entity_id)
                    .order_by(ForecastResult.created_at.desc())
                )
                .scalars()
                .first()
            )
            if latest is None:
                return {"status": "not_found", "entity_id": authorised_entity_id, "forecasts": []}
            run_id = latest.run_id

        rows = (
            db.execute(
                select(ForecastResult)
                .where(
                    ForecastResult.run_id == run_id,
                    ForecastResult.entity_id == authorised_entity_id,
                )
                .order_by(ForecastResult.forecast_date.asc())
            )
            .scalars()
            .all()
        )
        if not rows:
            return {"status": "not_found", "run_id": run_id, "forecasts": []}

        meta = rows[0].metadata_json or {}
        in_mv = db.get(ModelVersion, meta.get("inflow_model_version_id")) if meta.get("inflow_model_version_id") else None
        out_mv = db.get(ModelVersion, meta.get("outflow_model_version_id")) if meta.get("outflow_model_version_id") else None
        return {
            "status": "ok",
            "run_id": run_id,
            "entity_id": authorised_entity_id,
            "forecast_horizon": len(rows),
            "currency": rows[0].currency,
            "selected_model": {
                "inflows": meta.get("inflow_model"),
                "outflows": meta.get("outflow_model"),
            },
            "is_synthetic": any(r.is_synthetic for r in rows),
            "forecasts": [
                {
                    "forecast_date": str(r.forecast_date),
                    "horizon_day": r.horizon_day,
                    "predicted_inflows": str(r.predicted_inflows),
                    "predicted_outflows": str(r.predicted_outflows),
                    "predicted_balance": str(r.predicted_balance),
                    "predicted_liquidity_gap": str(r.predicted_liquidity_gap),
                }
                for r in rows
            ],
            "evaluation_metrics": {
                "inflows": in_mv.metrics_json if in_mv else None,
                "outflows": out_mv.metrics_json if out_mv else None,
            },
        }

    def get_liquidity_anomalies(entity_id: str, run_id: str | None = None) -> dict[str, Any]:
        _check_entity(entity_id, authorised_entity_id)
        stmt = select(AnomalyRecord).where(AnomalyRecord.entity_id == authorised_entity_id)
        if run_id:
            stmt = stmt.where(AnomalyRecord.run_id == run_id)
        rows = db.execute(stmt.order_by(AnomalyRecord.score.asc()).limit(25)).scalars().all()
        if not rows:
            return {"status": "not_found", "entity_id": authorised_entity_id, "run_id": run_id, "anomaly_records": [], "message": "No persisted anomaly records match this query. This does not establish that an anomaly scan found zero anomalies."}
        return {
            "status": "ok",
            "entity_id": authorised_entity_id,
            "anomaly_count": len(rows),
            "is_synthetic": any(r.is_synthetic for r in rows),
            "disclaimer": "Statistical anomalies do not establish confirmed fraud.",
            "anomaly_records": [
                {
                    "anomaly_id": r.anomaly_id,
                    "run_id": r.run_id,
                    "detected_date": str(r.detected_date),
                    "anomaly_type": r.anomaly_type,
                    "severity": r.severity,
                    "score": str(r.score) if r.score is not None else None,
                    "observed_amount": str(r.observed_amount) if r.observed_amount is not None else None,
                    "currency": r.currency,
                    "description": r.description,
                }
                for r in rows
            ],
        }

    def get_stress_assessment(
        entity_id: str,
        assessment_id: str | None = None,
        run_id: str | None = None,
    ) -> dict[str, Any]:
        _check_entity(entity_id, authorised_entity_id)
        row = None
        if assessment_id:
            candidate = db.get(StressAssessment, assessment_id)
            if candidate is not None:
                _check_entity(candidate.entity_id, authorised_entity_id)
                row = candidate
        else:
            stmt = select(StressAssessment).where(StressAssessment.entity_id == authorised_entity_id)
            if run_id:
                stmt = stmt.where(StressAssessment.run_id == run_id)
            row = db.execute(stmt.order_by(StressAssessment.created_at.desc())).scalars().first()

        if row is None:
            return {"status": "not_found", "entity_id": authorised_entity_id}
        return {
            "status": "ok",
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
            "is_synthetic": row.is_synthetic,
        }

    reg.register(
        RegisteredTool(
            name="get_liquidity_forecast",
            description="Retrieve persisted WF2 forecasts and metrics. Omit run_id to get the latest forecast for this entity; no run ID is required.",
            args_schema=GetByRunOrEntityArgs,
            func=get_liquidity_forecast,
        )
    )
    reg.register(
        RegisteredTool(
            name="get_liquidity_anomalies",
            description="Retrieve persisted anomaly records for this entity. Omit run_id unless the user specifies a particular analysis run.",
            args_schema=GetByRunOrEntityArgs,
            func=get_liquidity_anomalies,
        )
    )
    reg.register(
        RegisteredTool(
            name="get_stress_assessment",
            description="Retrieve persisted WF2 stress assessment. Omit both IDs to get the latest entity assessment.",
            args_schema=GetStressAssessmentArgs,
            func=get_stress_assessment,
        )
    )

    if allow_analytical_execution:
        def run_liquidity_forecast(
            entity_id: str,
            horizon_days: Literal[1, 3, 7, 14] = 7,
            minimum_buffer: str | None = "80000000.00",
        ) -> dict[str, Any]:
            _check_entity(entity_id, authorised_entity_id)
            safe_buf = _parse_decimal_str(
                minimum_buffer, field_name="minimum_buffer", default="80000000.00"
            )
            try:
                return run_forecast_pipeline(
                    db,
                    entity_id=authorised_entity_id,
                    horizon_days=horizon_days,
                    minimum_buffer=Decimal(safe_buf),
                    is_synthetic=True,
                )
            except InsufficientHistoryError as exc:
                return {"status": "insufficient_history", "error": str(exc)}

        def run_liquidity_anomaly_detection(
            entity_id: str,
            contamination: float = 0.05,
        ) -> dict[str, Any]:
            _check_entity(entity_id, authorised_entity_id)
            try:
                return run_anomaly_pipeline(
                    db,
                    entity_id=authorised_entity_id,
                    contamination=contamination,
                    is_synthetic=True,
                )
            except InsufficientHistoryError as exc:
                return {"status": "insufficient_history", "error": str(exc)}

        def assess_liquidity_stress(
            entity_id: str,
            projected_closing_balance: str,
            stress_outflow: str,
            minimum_buffer: str,
            moderate_buffer: str,
            critical_buffer: str | None = None,
            currency: str = "USD",
            anomaly_count: int = 0,
        ) -> dict[str, Any]:
            _check_entity(entity_id, authorised_entity_id)
            return run_stress_assessment_pipeline(
                db,
                entity_id=authorised_entity_id,
                projected_closing_balance=Decimal(str(projected_closing_balance)),
                stress_outflow=Decimal(str(stress_outflow)),
                minimum_buffer=Decimal(str(minimum_buffer)),
                moderate_buffer=Decimal(str(moderate_buffer)),
                critical_buffer=Decimal(str(critical_buffer)) if critical_buffer is not None else None,
                currency=currency,
                anomaly_count=anomaly_count,
                is_synthetic=True,
            )

        reg.register(
            RegisteredTool(
                name="run_liquidity_forecast",
                description="Execute the Phase 4 forecasting pipeline (naive/ETS/ARIMA/XGBoost). Use ONLY when explicitly requested.",
                args_schema=RunForecastArgs,
                func=run_liquidity_forecast,
            )
        )
        reg.register(
            RegisteredTool(
                name="run_liquidity_anomaly_detection",
                description="Execute Isolation Forest anomaly detection. Use ONLY when explicitly requested.",
                args_schema=RunAnomalyArgs,
                func=run_liquidity_anomaly_detection,
            )
        )
        reg.register(
            RegisteredTool(
                name="assess_liquidity_stress",
                description="Execute the deterministic WF2 stress assessment engine (does NOT invoke WF3). Use ONLY when explicitly requested.",
                args_schema=AssessStressArgs,
                func=assess_liquidity_stress,
            )
        )

    return reg

from __future__ import annotations

from dataclasses import asdict
from decimal import Decimal
from typing import Annotated, Any
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import AnalysisRun, ApprovalRequest, FundingStrategy
from app.db.session import get_db
from app.optimisation.bridge import load_entity_funding_options
from app.optimisation.funding_solver import (
    AllocationResult,
    solve_constrained_milp,
    solve_greedy_baseline,
)
from app.services.orchestrator import ensure_entity, record_audit_event

router = APIRouter(prefix="/funding", tags=["WF3 Funding Optimisation"])


class FundingOptimiseRequest(BaseModel):
    entity_id: str = Field(..., min_length=1, max_length=128)
    run_id: str | None = Field(default=None, max_length=128)
    required_funding: Decimal = Field(..., ge=0)
    currency: str = Field(default="USD", min_length=3, max_length=3)
    max_settlement_lag_days: int | None = Field(default=None, ge=0)
    min_maturity_days: int | None = Field(default=None, ge=0)
    evaluate_collateral: bool = True
    create_approval_request: bool = False
    requested_by: str = Field(default="liquidityos_backend", max_length=128)
    is_synthetic: bool = True


def _serialize_result(res: AllocationResult) -> dict[str, Any]:
    raw = asdict(res)
    for k in ("required_funding", "total_allocated", "unmet_requirement", "total_estimated_cost"):
        raw[k] = str(raw[k])
    return raw


def _persist_strategy(
    db: Session,
    *,
    run_id: str,
    entity_id: str,
    res: AllocationResult,
    is_synthetic: bool,
) -> FundingStrategy:
    strat = FundingStrategy(
        run_id=run_id,
        entity_id=entity_id,
        currency=res.currency,
        solver_method=res.solver_method,
        required_funding=res.required_funding,
        unmet_requirement=res.unmet_requirement,
        total_estimated_cost=res.total_estimated_cost,
        allocations_json=res.allocations,
        collateral_status=res.collateral_constraints_status,
        feasible=res.feasible,
        escalation_required=res.escalation_required,
        approval_required=res.approval_required,
        simulation_only=res.simulation_only,
        warnings_json=res.warnings,
        is_synthetic=is_synthetic,
    )
    db.add(strat)
    db.flush()
    return strat


@router.post("/optimise", status_code=status.HTTP_201_CREATED)
def optimise_funding(
    body: FundingOptimiseRequest,
    db: Annotated[Session, Depends(get_db)],
    request: Request,
) -> dict[str, Any]:
    cloud_user = getattr(request.state, "cloud_user", None)
    if cloud_user is not None:
        body = body.model_copy(update={"requested_by": cloud_user.username, "is_synthetic": True})
    run_id = body.run_id or f"RUN-OPT-{uuid4().hex[:10].upper()}"
    ensure_entity(db, body.entity_id, is_synthetic=body.is_synthetic)
    run = db.get(AnalysisRun, run_id)
    if run is None:
        run = AnalysisRun(
            run_id=run_id,
            entity_id=body.entity_id,
            status="running",
            orchestration_mode="backend",
            scenario="funding_optimisation",
            is_synthetic=body.is_synthetic,
            input_payload=body.model_dump(mode="json"),
        )
        db.add(run)
        db.flush()

    options = load_entity_funding_options(db, body.entity_id)
    milp_res = solve_constrained_milp(
        required_funding=body.required_funding,
        options=options,
        currency=body.currency,
        max_settlement_lag_days=body.max_settlement_lag_days,
        min_maturity_days=body.min_maturity_days,
        evaluate_collateral=body.evaluate_collateral,
    )
    greedy_res = solve_greedy_baseline(
        required_funding=body.required_funding,
        options=options,
        currency=body.currency,
    )

    strat = _persist_strategy(
        db, run_id=run_id, entity_id=body.entity_id, res=milp_res, is_synthetic=body.is_synthetic
    )
    _persist_strategy(
        db, run_id=run_id, entity_id=body.entity_id, res=greedy_res, is_synthetic=body.is_synthetic
    )

    approval_id: str | None = None
    if body.create_approval_request:
        apr = ApprovalRequest(
            run_id=run_id,
            entity_id=body.entity_id,
            strategy_id=strat.strategy_id,
            status="pending",
            requested_by=body.requested_by,
            is_synthetic=body.is_synthetic,
        )
        db.add(apr)
        db.flush()
        approval_id = apr.approval_id

    run.status = "completed"
    record_audit_event(
        db,
        run_id=run_id,
        workflow_id="wf3",
        event_type="funding_optimisation_completed",
        actor="funding_solver",
        new_state="feasible" if milp_res.feasible else "escalation_required",
        details={
            "strategy_id": strat.strategy_id,
            "approval_id": approval_id,
            "solver_method": milp_res.solver_method,
            "unmet_requirement": str(milp_res.unmet_requirement),
        },
    )
    db.commit()

    return {
        "strategy_id": strat.strategy_id,
        "run_id": run_id,
        "entity_id": body.entity_id,
        "approval_id": approval_id,
        "optimised": _serialize_result(milp_res),
        "greedy_baseline": _serialize_result(greedy_res),
        "cost_delta_vs_greedy": str(milp_res.total_estimated_cost - greedy_res.total_estimated_cost),
    }


@router.post("/compare")
def compare_strategies(
    body: FundingOptimiseRequest,
    db: Annotated[Session, Depends(get_db)],
) -> dict[str, Any]:
    options = load_entity_funding_options(db, body.entity_id)
    milp_res = solve_constrained_milp(
        required_funding=body.required_funding,
        options=options,
        currency=body.currency,
        max_settlement_lag_days=body.max_settlement_lag_days,
        min_maturity_days=body.min_maturity_days,
        evaluate_collateral=body.evaluate_collateral,
    )
    greedy_res = solve_greedy_baseline(
        required_funding=body.required_funding,
        options=options,
        currency=body.currency,
    )
    return {
        "entity_id": body.entity_id,
        "required_funding": str(body.required_funding),
        "currency": body.currency.upper(),
        "optimised": _serialize_result(milp_res),
        "greedy_baseline": _serialize_result(greedy_res),
        "cost_delta_vs_greedy": str(milp_res.total_estimated_cost - greedy_res.total_estimated_cost),
    }


@router.get("/strategies/{strategy_id}")
def get_strategy(
    strategy_id: str,
    db: Annotated[Session, Depends(get_db)],
) -> dict[str, Any]:
    s = db.get(FundingStrategy, strategy_id)
    if s is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Funding strategy '{strategy_id}' not found.",
        )
    return {
        "strategy_id": s.strategy_id,
        "run_id": s.run_id,
        "entity_id": s.entity_id,
        "currency": s.currency,
        "solver_method": s.solver_method,
        "required_funding": str(s.required_funding),
        "unmet_requirement": str(s.unmet_requirement),
        "total_estimated_cost": str(s.total_estimated_cost),
        "allocations": s.allocations_json,
        "collateral_status": s.collateral_status,
        "feasible": s.feasible,
        "escalation_required": s.escalation_required,
        "approval_required": s.approval_required,
        "simulation_only": s.simulation_only,
        "warnings": s.warnings_json,
    }


@router.get("/strategies/{strategy_id}/alternatives")
def get_strategy_alternatives(
    strategy_id: str,
    db: Annotated[Session, Depends(get_db)],
) -> list[dict[str, Any]]:
    s = db.get(FundingStrategy, strategy_id)
    if s is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Funding strategy '{strategy_id}' not found.",
        )
    alts = (
        db.execute(
            select(FundingStrategy)
            .where(
                FundingStrategy.run_id == s.run_id,
                FundingStrategy.strategy_id != strategy_id,
            )
            .order_by(FundingStrategy.total_estimated_cost.asc())
        )
        .scalars()
        .all()
    )
    return [
        {
            "strategy_id": a.strategy_id,
            "solver_method": a.solver_method,
            "total_estimated_cost": str(a.total_estimated_cost),
            "unmet_requirement": str(a.unmet_requirement),
            "feasible": a.feasible,
            "allocations": a.allocations_json,
        }
        for a in alts
    ]

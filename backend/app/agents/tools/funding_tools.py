from __future__ import annotations

from dataclasses import asdict
from decimal import Decimal, InvalidOperation
from typing import Any
from uuid import uuid4

from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.tools.liquidity_tools import EntityScopeError
from app.agents.tools.tool_registry import RegisteredTool, ToolRegistry
from app.db.models import AnalysisRun, CollateralRecord, FundingSource, FundingStrategy, StressAssessment
from app.optimisation.bridge import build_wf2_to_wf3_payload, load_entity_funding_options
from app.optimisation.funding_solver import (
    AllocationResult,
    solve_constrained_milp,
    solve_greedy_baseline,
)
from app.services.orchestrator import ensure_entity, record_audit_event


def _parse_money(raw: Any, field_name: str) -> str:
    if raw is None or (isinstance(raw, str) and not raw.strip()):
        raise ValueError(f"{field_name} must be a valid decimal amount.")
    cleaned = str(raw).strip().replace(",", "").replace("$", "")
    try:
        val = Decimal(cleaned)
    except InvalidOperation as exc:
        raise ValueError(f"{field_name}='{raw}' is not a valid decimal number.") from exc
    if not val.is_finite() or val < Decimal("0.00"):
        raise ValueError(f"{field_name} must be finite and non-negative.")
    return str(val.quantize(Decimal("0.01")))


def _check_entity(requested: str, authorised: str) -> None:
    if requested.strip() != authorised:
        raise EntityScopeError(
            f"Access denied: entity '{requested}' is outside authorised scope '{authorised}'."
        )


def _serialize_alloc(res: AllocationResult) -> dict[str, Any]:
    raw = asdict(res)
    for k in ("required_funding", "total_allocated", "unmet_requirement", "total_estimated_cost"):
        raw[k] = str(raw[k])
    return raw


class EntityOnlyArgs(BaseModel):
    entity_id: str = Field(..., min_length=1, max_length=128)


class StressRequirementArgs(BaseModel):
    entity_id: str = Field(..., min_length=1, max_length=128)
    stress_run_id: str | None = Field(
        default=None,
        max_length=128,
        description="Optional specific stress assessment run_id; omit to use the latest assessment.",
    )
    currency: str = Field(default="USD", min_length=3, max_length=3)


class GetFundingStrategyArgs(BaseModel):
    entity_id: str = Field(..., min_length=1, max_length=128)
    strategy_id: str | None = Field(
        default=None,
        max_length=128,
        description="Optional specific strategy_id; omit to retrieve the latest persisted strategy.",
    )


class OptimiseFundingArgs(BaseModel):
    entity_id: str = Field(..., min_length=1, max_length=128)
    required_funding: str
    currency: str = Field(default="USD", min_length=3, max_length=3)
    evaluate_collateral: bool = True
    max_settlement_lag_days: int | None = Field(default=None, ge=0)
    min_maturity_days: int | None = Field(default=None, ge=0)

    @field_validator("required_funding", mode="before")
    @classmethod
    def validate_required_funding(cls, v: Any) -> str:
        return _parse_money(v, "required_funding")


def build_funding_tool_registry(
    *,
    db: Session,
    authorised_entity_id: str,
    allow_optimisation_execution: bool = False,
    parent_run_id: str | None = None,
) -> ToolRegistry:
    """Build an isolated WF3 ToolRegistry backed strictly by Phase 5 MILP/bridge services."""
    reg = ToolRegistry()

    def get_funding_sources(entity_id: str) -> dict[str, Any]:
        _check_entity(entity_id, authorised_entity_id)
        rows = (
            db.execute(
                select(FundingSource)
                .where(FundingSource.entity_id == authorised_entity_id)
                .order_by(FundingSource.unit_cost.asc(), FundingSource.source_id.asc())
            )
            .scalars()
            .all()
        )
        return {
            "status": "ok" if rows else "not_found",
            "entity_id": authorised_entity_id,
            "source_count": len(rows),
            "is_synthetic": any(r.is_synthetic for r in rows),
            "sources": [
                {
                    "source_id": s.source_id,
                    "source_name": s.source_name,
                    "source_type": s.source_type,
                    "currency": s.currency,
                    "capacity": str(s.capacity),
                    "min_draw_amount": str(s.min_draw_amount),
                    "unit_cost": str(s.unit_cost),
                    "maturity_days": s.maturity_days,
                    "settlement_lag_days": s.settlement_lag_days,
                    "counterparty": s.counterparty,
                    "counterparty_limit": str(s.counterparty_limit) if s.counterparty_limit is not None else None,
                    "requires_collateral": s.requires_collateral,
                    "is_available": s.is_available,
                }
                for s in rows
            ],
        }

    def get_collateral_positions(entity_id: str) -> dict[str, Any]:
        _check_entity(entity_id, authorised_entity_id)
        rows = (
            db.execute(
                select(CollateralRecord)
                .where(CollateralRecord.entity_id == authorised_entity_id)
                .order_by(CollateralRecord.collateral_id.asc())
            )
            .scalars()
            .all()
        )
        total_mkt = sum((c.market_value for c in rows), start=Decimal("0.00"))
        total_elig = sum((c.eligible_value for c in rows if c.is_eligible), start=Decimal("0.00"))
        return {
            "status": "ok" if rows else "not_found",
            "entity_id": authorised_entity_id,
            "record_count": len(rows),
            "total_market_value": str(total_mkt),
            "total_eligible_value": str(total_elig),
            "note": "Always distinguish market_value from post-haircut eligible_value.",
            "is_synthetic": any(c.is_synthetic for c in rows),
            "collateral_records": [
                {
                    "collateral_id": c.collateral_id,
                    "source_id": c.source_id,
                    "asset_code": c.asset_code,
                    "asset_type": c.asset_type,
                    "currency": c.currency,
                    "market_value": str(c.market_value),
                    "haircut_pct": str(c.haircut_pct),
                    "eligible_value": str(c.eligible_value),
                    "is_eligible": c.is_eligible,
                }
                for c in rows
            ],
        }

    def get_funding_requirements_from_stress(
        entity_id: str,
        stress_run_id: str | None = None,
        currency: str = "USD",
    ) -> dict[str, Any]:
        _check_entity(entity_id, authorised_entity_id)
        stmt = select(StressAssessment).where(StressAssessment.entity_id == authorised_entity_id)
        if stress_run_id:
            stmt = stmt.where(StressAssessment.run_id == stress_run_id)
        row = db.execute(stmt.order_by(StressAssessment.created_at.desc())).scalars().first()
        if row is None:
            return {"status": "not_found", "entity_id": authorised_entity_id}

        bridged = build_wf2_to_wf3_payload(
            db=db,
            run_id=row.run_id,
            entity_id=authorised_entity_id,
            wf2_result={"shortfall": str(row.shortfall), "trigger_wf3": row.trigger_wf3},
            currency=currency,
        )
        return {
            "status": "ok",
            "assessment_id": row.assessment_id,
            "stress_run_id": row.run_id,
            "risk_level": row.risk_level,
            "required_funding": str(row.shortfall),
            "currency": row.currency,
            "trigger_wf3": row.trigger_wf3,
            "bridge_payload": bridged,
        }

    def get_funding_strategy(
        entity_id: str,
        strategy_id: str | None = None,
    ) -> dict[str, Any]:
        _check_entity(entity_id, authorised_entity_id)
        row = None
        if strategy_id:
            cand = db.get(FundingStrategy, strategy_id)
            if cand is not None:
                _check_entity(cand.entity_id, authorised_entity_id)
                row = cand
        else:
            row = (
                db.execute(
                    select(FundingStrategy)
                    .where(FundingStrategy.entity_id == authorised_entity_id)
                    .order_by(FundingStrategy.created_at.desc())
                )
                .scalars()
                .first()
            )
        if row is None:
            return {"status": "not_found", "entity_id": authorised_entity_id}
        return {
            "status": "ok",
            "strategy_id": row.strategy_id,
            "run_id": row.run_id,
            "entity_id": row.entity_id,
            "currency": row.currency,
            "solver_method": row.solver_method,
            "required_funding": str(row.required_funding),
            "unmet_requirement": str(row.unmet_requirement),
            "total_estimated_cost": str(row.total_estimated_cost),
            "allocations": row.allocations_json,
            "collateral_status": row.collateral_status,
            "feasible": row.feasible,
            "escalation_required": row.escalation_required,
            "approval_required": row.approval_required,
            "simulation_only": row.simulation_only,
            "warnings": row.warnings_json,
        }

    def compare_funding_strategies(
        entity_id: str,
        required_funding: str,
        currency: str = "USD",
        evaluate_collateral: bool = True,
        max_settlement_lag_days: int | None = None,
        min_maturity_days: int | None = None,
    ) -> dict[str, Any]:
        _check_entity(entity_id, authorised_entity_id)
        req = Decimal(_parse_money(required_funding, "required_funding"))
        options = load_entity_funding_options(db, authorised_entity_id)
        milp_res = solve_constrained_milp(
            required_funding=req,
            options=options,
            currency=currency,
            max_settlement_lag_days=max_settlement_lag_days,
            min_maturity_days=min_maturity_days,
            evaluate_collateral=evaluate_collateral,
        )
        greedy_res = solve_greedy_baseline(
            required_funding=req,
            options=options,
            currency=currency,
        )
        return {
            "status": "ok",
            "entity_id": authorised_entity_id,
            "required_funding": str(req),
            "currency": currency.upper(),
            "optimised": _serialize_alloc(milp_res),
            "greedy_baseline": _serialize_alloc(greedy_res),
            "cost_delta_vs_greedy": str(milp_res.total_estimated_cost - greedy_res.total_estimated_cost),
            "note": "Read-only comparison; no strategy persisted and no funding executed.",
        }

    reg.register(
        RegisteredTool(
            name="get_funding_sources",
            description="Retrieve authorised entity funding sources, capacities, unit costs, maturities, and limits.",
            args_schema=EntityOnlyArgs,
            func=get_funding_sources,
        )
    )
    reg.register(
        RegisteredTool(
            name="get_collateral_positions",
            description="Retrieve collateral market values, haircuts, and post-haircut eligible values.",
            args_schema=EntityOnlyArgs,
            func=get_collateral_positions,
        )
    )
    reg.register(
        RegisteredTool(
            name="get_funding_requirements_from_stress",
            description="Bridge WF2 stress assessment shortfall to WF3 eligible funding sources via backend bridge.",
            args_schema=StressRequirementArgs,
            func=get_funding_requirements_from_stress,
        )
    )
    reg.register(
        RegisteredTool(
            name="get_funding_strategy",
            description="Retrieve a persisted funding strategy by strategy_id or latest.",
            args_schema=GetFundingStrategyArgs,
            func=get_funding_strategy,
        )
    )
    reg.register(
        RegisteredTool(
            name="compare_funding_strategies",
            description="Read-only side-by-side comparison of SciPy MILP optimisation vs greedy Decimal baseline.",
            args_schema=OptimiseFundingArgs,
            func=compare_funding_strategies,
        )
    )

    if allow_optimisation_execution:
        def optimise_funding_strategy(
            entity_id: str,
            required_funding: str,
            currency: str = "USD",
            evaluate_collateral: bool = True,
            max_settlement_lag_days: int | None = None,
            min_maturity_days: int | None = None,
        ) -> dict[str, Any]:
            _check_entity(entity_id, authorised_entity_id)
            req = Decimal(_parse_money(required_funding, "required_funding"))
            run_id = parent_run_id or f"RUN-OPT-{uuid4().hex[:10].upper()}"
            ensure_entity(db, authorised_entity_id, is_synthetic=True)
            if db.get(AnalysisRun, run_id) is None:
                db.add(
                    AnalysisRun(
                        run_id=run_id,
                        entity_id=authorised_entity_id,
                        status="running",
                        orchestration_mode="backend",
                        scenario="funding_optimisation",
                        is_synthetic=True,
                        input_payload={"required_funding": str(req), "currency": currency.upper()},
                    )
                )
                db.flush()

            options = load_entity_funding_options(db, authorised_entity_id)
            milp_res = solve_constrained_milp(
                required_funding=req,
                options=options,
                currency=currency,
                max_settlement_lag_days=max_settlement_lag_days,
                min_maturity_days=min_maturity_days,
                evaluate_collateral=evaluate_collateral,
            )
            greedy_res = solve_greedy_baseline(
                required_funding=req,
                options=options,
                currency=currency,
            )

            strat = FundingStrategy(
                run_id=run_id,
                entity_id=authorised_entity_id,
                currency=milp_res.currency,
                solver_method=milp_res.solver_method,
                required_funding=milp_res.required_funding,
                unmet_requirement=milp_res.unmet_requirement,
                total_estimated_cost=milp_res.total_estimated_cost,
                allocations_json=milp_res.allocations,
                collateral_status=milp_res.collateral_constraints_status,
                feasible=milp_res.feasible,
                escalation_required=milp_res.escalation_required,
                approval_required=True,
                simulation_only=True,
                warnings_json=milp_res.warnings,
                is_synthetic=True,
            )
            db.add(strat)
            db.add(
                FundingStrategy(
                    run_id=run_id,
                    entity_id=authorised_entity_id,
                    currency=greedy_res.currency,
                    solver_method=greedy_res.solver_method,
                    required_funding=greedy_res.required_funding,
                    unmet_requirement=greedy_res.unmet_requirement,
                    total_estimated_cost=greedy_res.total_estimated_cost,
                    allocations_json=greedy_res.allocations,
                    collateral_status=greedy_res.collateral_constraints_status,
                    feasible=greedy_res.feasible,
                    escalation_required=greedy_res.escalation_required,
                    approval_required=True,
                    simulation_only=True,
                    warnings_json=greedy_res.warnings,
                    is_synthetic=True,
                )
            )
            db.flush()
            record_audit_event(
                db,
                run_id=run_id,
                workflow_id="wf3",
                event_type="funding_optimisation_completed",
                actor="funding_strategy_agent",
                new_state="feasible" if milp_res.feasible else "escalation_required",
                details={
                    "strategy_id": strat.strategy_id,
                    "unmet_requirement": str(milp_res.unmet_requirement),
                    "total_estimated_cost": str(milp_res.total_estimated_cost),
                },
            )
            db.commit()
            return {
                "status": "ok",
                "strategy_id": strat.strategy_id,
                "run_id": run_id,
                "optimised": _serialize_alloc(milp_res),
                "greedy_baseline": _serialize_alloc(greedy_res),
                "cost_delta_vs_greedy": str(
                    milp_res.total_estimated_cost - greedy_res.total_estimated_cost
                ),
                "approval_required": True,
                "simulation_only": True,
                "live_execution_permitted": False,
            }

        reg.register(
            RegisteredTool(
                name="optimise_funding_strategy",
                description=(
                    "Execute and persist the constrained SciPy MILP funding optimisation (and greedy baseline). "
                    "Recommendation only — NOT approval or execution. Use ONLY when explicitly requested."
                ),
                args_schema=OptimiseFundingArgs,
                func=optimise_funding_strategy,
            )
        )

    return reg

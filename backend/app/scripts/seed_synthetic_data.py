"""Idempotent CLI script to seed deterministic synthetic data into PostgreSQL.

Usage (from backend/):
    .\\.venv\\Scripts\\python.exe -m app.scripts.seed_synthetic_data
"""
from __future__ import annotations

from decimal import Decimal
from sqlalchemy.orm import Session

from app.db.models import (
    AnalysisRun,
    ApprovalRequest,
    BankAccount,
    CollateralRecord,
    Entity,
    FinancialTransaction,
    FundingSource,
    FundingStrategy,
    LiquidityPosition,
    ModelVersion,
    StressAssessment,
    TreasuryAction,
)
from app.db.session import SessionLocal
from app.services.synthetic_data import SyntheticDataset, generate_synthetic_dataset


def _upsert(db: Session, model_cls, pk_value: str, data: dict) -> bool:
    """Insert row if primary key does not exist; never overwrite existing records."""
    if db.get(model_cls, pk_value) is not None:
        return False
    db.add(model_cls(**data))
    return True


def seed_dataset(db: Session, ds: SyntheticDataset) -> dict[str, int]:
    """Seed the synthetic dataset non-destructively and return inserted counts."""
    counts = {
        "entities": 0,
        "bank_accounts": 0,
        "funding_sources": 0,
        "collateral_records": 0,
        "financial_transactions": 0,
        "liquidity_positions": 0,
        "analysis_runs": 0,
        "stress_assessments": 0,
        "funding_strategies": 0,
        "approval_requests": 0,
        "treasury_actions": 0,
        "model_versions": 0,
    }

    for row in ds.entities:
        if _upsert(db, Entity, row["entity_id"], row):
            counts["entities"] += 1
    db.flush()

    for row in ds.bank_accounts:
        if _upsert(db, BankAccount, row["account_id"], row):
            counts["bank_accounts"] += 1
    db.flush()

    for row in ds.funding_sources:
        if _upsert(db, FundingSource, row["source_id"], row):
            counts["funding_sources"] += 1
    db.flush()

    for row in ds.collateral_records:
        if _upsert(db, CollateralRecord, row["collateral_id"], row):
            counts["collateral_records"] += 1
    db.flush()

    for row in ds.financial_transactions:
        if _upsert(db, FinancialTransaction, row["transaction_id"], row):
            counts["financial_transactions"] += 1

    for row in ds.liquidity_positions:
        if _upsert(db, LiquidityPosition, row["position_id"], row):
            counts["liquidity_positions"] += 1

    # Placeholder model version registry record (no ML trained yet in Phase 3)
    if _upsert(
        db,
        ModelVersion,
        "MOD-BASELINE-RULES-V1",
        {
            "model_version_id": "MOD-BASELINE-RULES-V1",
            "model_name": "stress_threshold_classifier",
            "model_type": "rule_based_baseline",
            "version_tag": "1.0.0",
            "algorithm": "deterministic_buffer_thresholds",
            "is_active": True,
            "metrics_json": {},
            "metadata_json": {"note": "Phase 3 placeholder; ML models arrive in Phase 4."},
        },
    ):
        counts["model_versions"] += 1

    # Seed one deterministic reference record chain for each of the 8 scenarios.
    for sc in ds.scenarios:
        run_id = f"RUN-SYN-{sc['scenario_id'].upper()}"
        if _upsert(
            db,
            AnalysisRun,
            run_id,
            {
                "run_id": run_id,
                "entity_id": sc["entity_id"],
                "status": "completed",
                "orchestration_mode": "backend",
                "scenario": sc["scenario_id"],
                "is_synthetic": True,
                "input_payload": {
                    "opening_balance": str(sc["opening_balance"]),
                    "expected_inflows": str(sc["expected_inflows"]),
                    "expected_outflows": str(sc["expected_outflows"]),
                    "stress_outflow": str(sc["stress_outflow"]),
                    "minimum_buffer": str(sc["minimum_buffer"]),
                    "moderate_buffer": str(sc["moderate_buffer"]),
                },
            },
        ):
            counts["analysis_runs"] += 1
        db.flush()

        assessment_id = f"STR-SYN-{sc['scenario_id'].upper()}"
        if _upsert(
            db,
            StressAssessment,
            assessment_id,
            {
                "assessment_id": assessment_id,
                "run_id": run_id,
                "entity_id": sc["entity_id"],
                "currency": "USD",
                "projected_closing_balance": sc["projected_closing_balance"],
                "stress_outflow": sc["stress_outflow"],
                "minimum_buffer": sc["minimum_buffer"],
                "moderate_buffer": sc["moderate_buffer"],
                "stressed_balance": sc["stressed_balance"],
                "shortfall": sc["shortfall"],
                "risk_level": sc["computed_risk_level"],
                "trigger_wf3": sc["computed_trigger_wf3"],
                "explanation": f"Synthetic scenario: {sc['title']}",
                "metadata_json": {"seed": ds.seed, "is_synthetic": True},
                "is_synthetic": True,
            },
        ):
            counts["stress_assessments"] += 1

        if sc["computed_trigger_wf3"]:
            # Compute deterministic greedy baseline allocation for the scenario
            eligible = [
                s
                for s in ds.funding_sources
                if s["source_id"] not in sc["unavailable_source_ids"]
            ]
            eligible.sort(key=lambda s: (s["unit_cost"], s["source_id"]))
            remaining = sc["shortfall"]
            allocs = []
            total_cost = Decimal("0.00")
            for src in eligible:
                take = min(remaining, src["capacity"])
                if take > 0:
                    allocs.append(
                        {
                            "source_id": src["source_id"],
                            "amount": str(take),
                            "unit_cost": str(src["unit_cost"]),
                        }
                    )
                    total_cost += (take * src["unit_cost"]).quantize(Decimal("0.01"))
                    remaining -= take

            strategy_id = f"STG-SYN-{sc['scenario_id'].upper()}"
            if _upsert(
                db,
                FundingStrategy,
                strategy_id,
                {
                    "strategy_id": strategy_id,
                    "run_id": run_id,
                    "entity_id": sc["entity_id"],
                    "currency": "USD",
                    "solver_method": "greedy_baseline",
                    "required_funding": sc["shortfall"],
                    "unmet_requirement": remaining,
                    "total_estimated_cost": total_cost,
                    "allocations_json": allocs,
                    "collateral_status": "not_evaluated",
                    "feasible": remaining == 0,
                    "escalation_required": remaining > 0,
                    "approval_required": True,
                    "simulation_only": True,
                    "warnings_json": ["Synthetic reference scenario; simulation only."],
                    "is_synthetic": True,
                },
            ):
                counts["funding_strategies"] += 1
            db.flush()

            approval_id = f"APR-SYN-{sc['scenario_id'].upper()}"
            decision = sc["expected_decision"]
            if _upsert(
                db,
                ApprovalRequest,
                approval_id,
                {
                    "approval_id": approval_id,
                    "run_id": run_id,
                    "entity_id": sc["entity_id"],
                    "strategy_id": strategy_id,
                    "status": decision,
                    "approval_ref": (
                        f"REF-SYN-{sc['scenario_id'].upper()}"
                        if decision in ("approved", "rejected")
                        else None
                    ),
                    "requested_by": "synthetic_generator",
                    "decided_by": (
                        "synthetic_approver" if decision in ("approved", "rejected") else None
                    ),
                    "decision_notes": f"Synthetic scenario decision={decision}",
                    "is_synthetic": True,
                },
            ):
                counts["approval_requests"] += 1
            db.flush()

            action_state = {
                "pending": "pending_approval",
                "approved": "simulated",
                "rejected": "rejected",
            }[decision]
            action_id = f"ACT-SYN-{sc['scenario_id'].upper()}"
            if _upsert(
                db,
                TreasuryAction,
                action_id,
                {
                    "action_id": action_id,
                    "run_id": run_id,
                    "entity_id": sc["entity_id"],
                    "strategy_id": strategy_id,
                    "approval_id": approval_id,
                    "action_type": "funding_draw_simulation",
                    "total_amount": sc["shortfall"] - remaining,
                    "currency": "USD",
                    "simulation_status": action_state,
                    "simulation_only": True,
                    "live_execution_permitted": False,
                    "actions_json": allocs,
                    "is_synthetic": True,
                },
            ):
                counts["treasury_actions"] += 1

    db.commit()
    return counts


def main() -> None:
    ds = generate_synthetic_dataset(seed=42, history_days=90)
    with SessionLocal() as db:
        counts = seed_dataset(db, ds)
    print("Seeded synthetic dataset (idempotent):")
    for table_name, inserted in counts.items():
        print(f"  {table_name}: +{inserted}")


if __name__ == "__main__":
    main()

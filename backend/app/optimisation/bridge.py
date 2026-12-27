from __future__ import annotations

from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import CollateralRecord, FundingSource
from app.optimisation.funding_solver import FundingOption


def load_entity_funding_options(db: Session, entity_id: str) -> list[FundingOption]:
    """Load real funding sources & eligible post-haircut collateral from PostgreSQL."""
    sources = (
        db.execute(select(FundingSource).where(FundingSource.entity_id == entity_id))
        .scalars()
        .all()
    )
    collateral_rows = (
        db.execute(
            select(CollateralRecord).where(
                CollateralRecord.entity_id == entity_id,
                CollateralRecord.is_eligible.is_(True),
            )
        )
        .scalars()
        .all()
    )
    col_by_source: dict[str, Decimal] = {}
    for col in collateral_rows:
        if col.source_id:
            col_by_source[col.source_id] = col_by_source.get(col.source_id, Decimal("0.00")) + col.eligible_value

    return [
        FundingOption(
            source_id=s.source_id,
            capacity=s.capacity,
            unit_cost=s.unit_cost,
            currency=s.currency,
            min_draw_amount=s.min_draw_amount,
            maturity_days=s.maturity_days,
            settlement_lag_days=s.settlement_lag_days,
            counterparty=s.counterparty,
            counterparty_limit=s.counterparty_limit,
            requires_collateral=s.requires_collateral,
            eligible_collateral_value=col_by_source.get(s.source_id, Decimal("0.00")),
            is_available=s.is_available,
        )
        for s in sources
    ]


def build_wf2_to_wf3_payload(
    *,
    db: Session,
    run_id: str,
    entity_id: str,
    wf2_result: dict[str, Any],
    currency: str = "USD",
) -> dict[str, Any]:
    """Explicit backend WF2-to-WF3 schema bridge (replaces absent bridge component)."""
    shortfall = Decimal(str(wf2_result["shortfall"]))
    options = load_entity_funding_options(db, entity_id)
    eligible_sources = [
        {
            "source_id": o.source_id,
            "capacity": str(o.capacity),
            "unit_cost": str(o.unit_cost),
            "currency": o.currency,
        }
        for o in options
        if o.is_available and o.currency.upper() == currency.upper()
    ]
    return {
        "run_id": run_id,
        "entity_id": entity_id,
        "payload": {
            "shortfall": str(shortfall),
            "sources": eligible_sources,
        },
        "metadata": {
            "source": "liquidityos_backend",
            "version": "1.0",
            "bridge": "wf2_to_wf3_backend_service",
            "trigger_wf3": bool(wf2_result.get("trigger_wf3", False)),
        },
    }

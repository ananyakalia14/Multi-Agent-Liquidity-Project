from __future__ import annotations

import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import FinancialTransaction, LiquidityPosition


class InsufficientHistoryError(ValueError):
    """Raised when available historical observations do not meet minimum training thresholds."""


def load_daily_liquidity_frame(
    db: Session,
    entity_id: str,
    *,
    min_observations: int = 30,
) -> pd.DataFrame:
    """Build a strictly chronologically ordered daily DataFrame from PostgreSQL."""
    positions = (
        db.execute(
            select(LiquidityPosition)
            .where(LiquidityPosition.entity_id == entity_id)
            .order_by(LiquidityPosition.as_of_date.asc())
        )
        .scalars()
        .all()
    )
    if len(positions) < min_observations:
        raise InsufficientHistoryError(
            f"Entity '{entity_id}' has {len(positions)} daily observations; "
            f"minimum required is {min_observations}."
        )

    tx_rows = (
        db.execute(
            select(FinancialTransaction)
            .where(FinancialTransaction.entity_id == entity_id)
            .order_by(FinancialTransaction.value_date.asc())
        )
        .scalars()
        .all()
    )
    tx_by_date: dict = {}
    for t in tx_rows:
        entry = tx_by_date.setdefault(t.value_date, {"tx_count": 0, "tx_total": 0.0})
        entry["tx_count"] += 1
        entry["tx_total"] += float(t.amount)

    records = []
    for p in positions:
        tx_meta = tx_by_date.get(p.as_of_date, {"tx_count": 0, "tx_total": 0.0})
        tx_count = tx_meta["tx_count"]
        avg_tx = (tx_meta["tx_total"] / tx_count) if tx_count > 0 else 0.0
        records.append(
            {
                "date": pd.Timestamp(p.as_of_date),
                "opening_balance": float(p.opening_balance),
                "inflows": float(p.total_inflows),
                "outflows": float(p.total_outflows),
                "net_flow": float(p.net_flow),
                "closing_balance": float(p.closing_balance),
                "tx_count": int(tx_count),
                "avg_tx_amount": float(avg_tx),
                "scenario_tag": p.scenario_tag,
                "is_synthetic": bool(p.is_synthetic),
                "currency": p.currency,
            }
        )

    df = pd.DataFrame(records).sort_values("date").reset_index(drop=True)
    return df

from __future__ import annotations

from collections import Counter
from datetime import date, datetime, timezone
from decimal import ROUND_HALF_UP, Decimal
from typing import Any
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import (
    AnalysisRun,
    AuditLog,
    BankAccount,
    FinancialTransaction,
    LiquidityPosition,
)
from app.schemas.reconciliation import (
    DataQualityMetrics,
    ReconciliationExceptionItem,
    ReconciliationReportResponse,
    ReconciliationRunRequest,
)
from app.services.orchestrator import ensure_entity, record_audit_event

TWO_DP = Decimal("0.01")


def _q(value: Decimal | str | int | float) -> Decimal:
    return Decimal(str(value)).quantize(TWO_DP, rounding=ROUND_HALF_UP)


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def run_reconciliation(
    db: Session,
    req: ReconciliationRunRequest,
) -> ReconciliationReportResponse:
    """Deterministic Decimal-based WF1 liquidity reconstruction & reconciliation."""
    currency = req.currency.strip().upper()
    run_id = req.run_id or f"RUN-RECON-{uuid4().hex[:10].upper()}"
    ensure_entity(db, req.entity_id, is_synthetic=req.is_synthetic)

    run = db.get(AnalysisRun, run_id)
    if run is None:
        run = AnalysisRun(
            run_id=run_id,
            entity_id=req.entity_id,
            status="running",
            orchestration_mode="backend",
            scenario="reconciliation",
            is_synthetic=req.is_synthetic,
            input_payload=req.model_dump(mode="json"),
        )
        db.add(run)
        db.flush()

    accounts = (
        db.execute(
            select(BankAccount)
            .where(BankAccount.entity_id == req.entity_id)
            .order_by(BankAccount.account_id.asc())
        )
        .scalars()
        .all()
    )
    tx_stmt = select(FinancialTransaction).where(FinancialTransaction.entity_id == req.entity_id)
    if req.as_of_date is not None:
        tx_stmt = tx_stmt.where(FinancialTransaction.value_date == req.as_of_date)
    transactions = (
        db.execute(tx_stmt.order_by(FinancialTransaction.value_date.asc(), FinancialTransaction.transaction_id.asc()))
        .scalars()
        .all()
    )

    exceptions: list[ReconciliationExceptionItem] = []
    warnings: list[str] = []

    if not accounts:
        warnings.append("No bank accounts found for entity; opening balance defaults to 0.00.")
    if not transactions:
        warnings.append("No matching financial transactions found for the requested scope.")

    # Latest liquidity position snapshot (for opening/observed fallback if not provided).
    pos_stmt = select(LiquidityPosition).where(LiquidityPosition.entity_id == req.entity_id)
    if req.as_of_date is not None:
        pos_stmt = pos_stmt.where(LiquidityPosition.as_of_date == req.as_of_date)
    pos_snapshot = db.execute(pos_stmt.order_by(LiquidityPosition.as_of_date.desc())).scalars().first()

    if pos_snapshot is not None:
        opening_balance = _q(pos_snapshot.opening_balance)
        observed_closing = (
            _q(req.observed_closing_balance)
            if req.observed_closing_balance is not None
            else _q(pos_snapshot.closing_balance)
        )
        effective_date = pos_snapshot.as_of_date
    else:
        opening_balance = sum((_q(a.opening_balance) for a in accounts), start=Decimal("0.00"))
        observed_closing = (
            _q(req.observed_closing_balance)
            if req.observed_closing_balance is not None
            else None
        )
        effective_date = req.as_of_date

    # 1. Duplicate ID & currency & missing-reference checks
    id_counts = Counter(t.transaction_id for t in transactions)
    dup_ids = {tid for tid, cnt in id_counts.items() if cnt > 1}
    duplicate_count = 0
    missing_ref_count = 0
    currency_mismatch_count = 0
    total_inflows = Decimal("0.00")
    total_outflows = Decimal("0.00")

    # Also detect identical business signature duplicates (same account, date, direction, amount, category).
    sig_seen: dict[tuple[Any, ...], str] = {}
    for t in transactions:
        amt = _q(t.amount)
        if t.currency.upper() != currency:
            currency_mismatch_count += 1
            exceptions.append(
                ReconciliationExceptionItem(
                    exception_type="currency_mismatch",
                    severity="high",
                    transaction_id=t.transaction_id,
                    account_id=t.account_id,
                    observed_amount=amt,
                    currency=t.currency,
                    description=f"Transaction currency '{t.currency}' does not match base '{currency}'.",
                )
            )
            continue

        if not t.counterparty or not t.category:
            missing_ref_count += 1
            exceptions.append(
                ReconciliationExceptionItem(
                    exception_type="missing_reference",
                    severity="warning",
                    transaction_id=t.transaction_id,
                    account_id=t.account_id,
                    observed_amount=amt,
                    currency=t.currency,
                    description="Missing counterparty or category business reference.",
                )
            )

        if t.transaction_id in dup_ids:
            duplicate_count += 1
            exceptions.append(
                ReconciliationExceptionItem(
                    exception_type="duplicate",
                    severity="high",
                    transaction_id=t.transaction_id,
                    account_id=t.account_id,
                    observed_amount=amt,
                    currency=t.currency,
                    description="Duplicate transaction_id detected.",
                )
            )
        else:
            sig = (t.account_id, t.value_date, t.direction, amt, t.category, t.counterparty or "")
            if sig in sig_seen:
                duplicate_count += 1
                exceptions.append(
                    ReconciliationExceptionItem(
                        exception_type="duplicate",
                        severity="warning",
                        transaction_id=t.transaction_id,
                        account_id=t.account_id,
                        observed_amount=amt,
                        currency=t.currency,
                        description=f"Potential duplicate matching signature of '{sig_seen[sig]}'.",
                        evidence={"matched_transaction_id": sig_seen[sig]},
                    )
                )
            else:
                sig_seen[sig] = t.transaction_id

        if t.direction == "inflow":
            total_inflows += amt
        elif t.direction == "outflow":
            total_outflows += amt
        else:
            exceptions.append(
                ReconciliationExceptionItem(
                    exception_type="conflicting_record",
                    severity="high",
                    transaction_id=t.transaction_id,
                    account_id=t.account_id,
                    observed_amount=amt,
                    currency=t.currency,
                    description=f"Invalid transaction direction '{t.direction}'.",
                )
            )

    net_projected_flow = _q(total_inflows - total_outflows)
    projected_closing = _q(opening_balance + net_projected_flow)

    # 2. Deterministic matching against optional expected_transactions
    matched_count = 0
    probable_count = 0
    unmatched_count = 0
    used_tx_ids: set[str] = set()

    if req.expected_transactions:
        for exp in req.expected_transactions:
            exp_id = exp.get("transaction_id")
            exp_acc = exp.get("account_id")
            exp_dir = exp.get("direction")
            exp_amt = _q(exp["amount"]) if exp.get("amount") is not None else None
            exp_cur = str(exp.get("currency", currency)).upper()
            exp_date_raw = exp.get("value_date")
            exp_date = date.fromisoformat(exp_date_raw) if isinstance(exp_date_raw, str) else exp_date_raw

            # Exact match hierarchy: ID, or account + dir + amount + currency + date
            exact = None
            for t in transactions:
                if t.transaction_id in used_tx_ids:
                    continue
                if exp_id and t.transaction_id == exp_id and _q(t.amount) == exp_amt and t.currency.upper() == exp_cur:
                    exact = t
                    break
                if (
                    exp_acc == t.account_id
                    and exp_dir == t.direction
                    and exp_amt == _q(t.amount)
                    and exp_cur == t.currency.upper()
                    and exp_date == t.value_date
                ):
                    exact = t
                    break

            if exact is not None:
                used_tx_ids.add(exact.transaction_id)
                matched_count += 1
                continue

            # Probable match: account + dir + amount + currency within date tolerance
            probable = None
            if exp_date is not None:
                for t in transactions:
                    if t.transaction_id in used_tx_ids:
                        continue
                    day_diff = abs((t.value_date - exp_date).days)
                    if (
                        exp_acc == t.account_id
                        and exp_dir == t.direction
                        and exp_amt == _q(t.amount)
                        and exp_cur == t.currency.upper()
                        and day_diff <= req.date_tolerance_days
                    ):
                        probable = t
                        break

            if probable is not None:
                used_tx_ids.add(probable.transaction_id)
                probable_count += 1
                exceptions.append(
                    ReconciliationExceptionItem(
                        exception_type="probable_match",
                        severity="info",
                        transaction_id=probable.transaction_id,
                        account_id=probable.account_id,
                        expected_amount=exp_amt,
                        observed_amount=_q(probable.amount),
                        currency=probable.currency,
                        description=f"Matched within {req.date_tolerance_days}d tolerance (not auto-merged).",
                    )
                )
            else:
                unmatched_count += 1
                exceptions.append(
                    ReconciliationExceptionItem(
                        exception_type="unmatched",
                        severity="high",
                        transaction_id=exp_id,
                        account_id=exp_acc,
                        expected_amount=exp_amt,
                        currency=exp_cur,
                        description="Expected transaction could not be matched to recorded transactions.",
                    )
                )
    else:
        matched_count = len(transactions) - currency_mismatch_count
        warnings.append(
            "No external expected_transactions list provided; matching evaluated internally against recorded transactions only."
        )

    # 3. Reconciliation variance
    variance: Decimal | None = None
    if observed_closing is not None:
        variance = _q(projected_closing - observed_closing)
        if variance != Decimal("0.00"):
            exceptions.append(
                ReconciliationExceptionItem(
                    exception_type="balance_variance",
                    severity="high",
                    expected_amount=projected_closing,
                    observed_amount=observed_closing,
                    currency=currency,
                    description=f"Calculated balance ({projected_closing}) differs from observed ({observed_closing}) by {variance}.",
                )
            )

    total_tx = len(transactions)
    completeness = _q(
        Decimal(max(0, total_tx - missing_ref_count)) / Decimal(max(1, total_tx))
    )

    has_high = any(e.severity == "high" for e in exceptions)
    has_warn = any(e.severity == "warning" for e in exceptions)
    if has_high:
        recon_status = "discrepancy_detected"
    elif has_warn or warnings:
        recon_status = "reconciled_with_warnings"
    else:
        recon_status = "reconciled"

    dq = DataQualityMetrics(
        total_transactions_evaluated=total_tx,
        completeness_ratio=completeness,
        duplicate_count=duplicate_count,
        missing_reference_count=missing_ref_count,
        unmatched_transaction_count=unmatched_count,
        currency_inconsistency_count=currency_mismatch_count,
        balance_variance=variance,
        reconciliation_completion_status=recon_status,
    )

    report = ReconciliationReportResponse(
        run_id=run_id,
        entity_id=req.entity_id,
        currency=currency,
        as_of_date=effective_date,
        opening_balance=opening_balance,
        total_inflows=total_inflows,
        total_outflows=total_outflows,
        net_projected_flow=net_projected_flow,
        projected_closing_balance=projected_closing,
        observed_closing_balance=observed_closing,
        reconciliation_variance=variance,
        matched_transaction_count=matched_count,
        probable_match_count=probable_count,
        unmatched_transaction_count=unmatched_count,
        duplicate_transaction_count=duplicate_count,
        data_quality_metrics=dq,
        exceptions=exceptions,
        reconciliation_status=recon_status,
        warnings=warnings,
        created_at=_utcnow(),
    )

    # Persist snapshot via audit log (without mutating existing historical liquidity_positions rows).
    run.status = "completed"
    record_audit_event(
        db,
        run_id=run_id,
        workflow_id="wf1",
        event_type="wf1_reconciliation_completed",
        actor="reconciliation_engine",
        previous_state="running",
        new_state=recon_status,
        details=report.model_dump(mode="json"),
    )
    db.commit()
    return report


def get_reconciliation_report(db: Session, run_id: str) -> ReconciliationReportResponse | None:
    audit = (
        db.execute(
            select(AuditLog)
            .where(
                AuditLog.run_id == run_id,
                AuditLog.event_type == "wf1_reconciliation_completed",
            )
            .order_by(AuditLog.created_at.desc())
        )
        .scalars()
        .first()
    )
    if audit is None:
        return None
    return ReconciliationReportResponse.model_validate(audit.details)

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas.reconciliation import (
    ReconciliationExceptionItem,
    ReconciliationReportResponse,
    ReconciliationRunRequest,
)
from app.services.reconciliation_engine import get_reconciliation_report, run_reconciliation

router = APIRouter(prefix="/reconciliation", tags=["WF1 Reconciliation"])


@router.post("/run", response_model=ReconciliationReportResponse, status_code=status.HTTP_201_CREATED)
def trigger_reconciliation(
    body: ReconciliationRunRequest,
    db: Annotated[Session, Depends(get_db)],
) -> ReconciliationReportResponse:
    return run_reconciliation(db, body)


@router.get("/{run_id}", response_model=ReconciliationReportResponse)
def get_reconciliation(
    run_id: str,
    db: Annotated[Session, Depends(get_db)],
) -> ReconciliationReportResponse:
    report = get_reconciliation_report(db, run_id)
    if report is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Reconciliation report for run_id '{run_id}' not found.",
        )
    return report


@router.get("/{run_id}/report", response_model=ReconciliationReportResponse)
def get_reconciliation_full_report(
    run_id: str,
    db: Annotated[Session, Depends(get_db)],
) -> ReconciliationReportResponse:
    return get_reconciliation(run_id, db)


@router.get("/{run_id}/exceptions", response_model=list[ReconciliationExceptionItem])
def get_reconciliation_exceptions(
    run_id: str,
    db: Annotated[Session, Depends(get_db)],
) -> list[ReconciliationExceptionItem]:
    return get_reconciliation(run_id, db).exceptions

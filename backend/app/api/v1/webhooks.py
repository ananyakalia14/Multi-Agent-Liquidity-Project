from __future__ import annotations

from datetime import datetime, timezone
from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.security import verify_webhook_signature
from app.db.models import AnalysisRun, WorkflowExecution
from app.db.session import get_db
from app.schemas.analyses import AgentiQXWebhookPayload
from app.schemas.envelopes import WorkflowKey
from app.services.orchestrator import record_audit_event

router = APIRouter(prefix="/webhooks", tags=["AgentiQX Webhooks"])


@router.post("/agentiqx/{workflow_key}")
async def receive_agentiqx_webhook(
    workflow_key: WorkflowKey,
    request: Request,
    payload: AgentiQXWebhookPayload,
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
    x_agentiqx_signature: Annotated[str | None, Header(alias="X-AgentiQX-Signature")] = None,
) -> dict[str, str]:
    raw_body = await request.body()
    if not verify_webhook_signature(raw_body, x_agentiqx_signature, settings.webhook_signing_secret):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid webhook signature.",
        )

    execution: WorkflowExecution | None = None
    if payload.execution_id:
        execution = db.get(WorkflowExecution, payload.execution_id)
    if execution is None and payload.external_execution_id:
        execution = db.execute(
            select(WorkflowExecution).where(
                WorkflowExecution.external_execution_id == payload.external_execution_id
            )
        ).scalar_one_or_none()
    if execution is None:
        execution = db.execute(
            select(WorkflowExecution)
            .where(
                WorkflowExecution.run_id == payload.run_id,
                WorkflowExecution.workflow_key == workflow_key,
            )
            .order_by(WorkflowExecution.created_at.desc())
        ).scalars().first()

    if execution is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No matching execution found for run_id='{payload.run_id}' and workflow='{workflow_key}'.",
        )

    previous_status = execution.status
    execution.status = payload.status
    if payload.external_execution_id:
        execution.external_execution_id = payload.external_execution_id
    execution.result_payload = payload.result
    execution.warnings = payload.warnings
    execution.errors = payload.errors
    execution.execution_metadata = payload.execution_metadata
    if payload.status in ("completed", "failed", "timeout"):
        execution.completed_at = datetime.now(timezone.utc)

    run = db.get(AnalysisRun, execution.run_id)
    if run is not None:
        run.status = payload.status

    record_audit_event(
        db,
        run_id=execution.run_id,
        workflow_id=workflow_key,
        event_type="agentiqx_webhook_received",
        actor="agentiqx_webhook",
        previous_state=previous_status,
        new_state=payload.status,
        details={"execution_id": execution.execution_id},
    )
    db.commit()
    return {
        "status": "accepted",
        "execution_id": execution.execution_id,
        "workflow_key": workflow_key,
    }

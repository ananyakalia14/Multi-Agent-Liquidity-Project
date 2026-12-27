from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_orchestrator
from app.db.models import WorkflowExecution
from app.db.session import get_db
from app.schemas.analyses import (
    WorkflowExecuteRequest,
    WorkflowExecuteResponse,
    WorkflowExecutionSummary,
)
from app.schemas.envelopes import WorkflowKey
from app.services.orchestrator import WorkflowOrchestrator

router = APIRouter(prefix="/workflows", tags=["Workflow Execution"])


@router.get("/executions", response_model=list[WorkflowExecutionSummary])
def list_workflow_executions(
    db: Annotated[Session, Depends(get_db)],
    workflow_key: WorkflowKey | None = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 100,
) -> list[WorkflowExecutionSummary]:
    stmt = select(WorkflowExecution)
    if workflow_key:
        stmt = stmt.where(WorkflowExecution.workflow_key == workflow_key)
    rows = (
        db.execute(stmt.order_by(WorkflowExecution.created_at.desc()).limit(limit))
        .scalars()
        .all()
    )
    return [
        WorkflowExecutionSummary(
            execution_id=e.execution_id,
            run_id=e.run_id,
            workflow_key=e.workflow_key,
            status=e.status,
            external_execution_id=e.external_execution_id,
            invoke_url_configured=e.invoke_url_configured,
            http_status_code=e.http_status_code,
            warnings=e.warnings,
            errors=e.errors,
            result_payload=e.result_payload,
            started_at=e.started_at,
            completed_at=e.completed_at,
            created_at=e.created_at,
        )
        for e in rows
    ]


@router.post("/{workflow_key}/execute", response_model=WorkflowExecuteResponse)
async def execute_workflow(
    workflow_key: WorkflowKey,
    body: WorkflowExecuteRequest,
    db: Annotated[Session, Depends(get_db)],
    orchestrator: Annotated[WorkflowOrchestrator, Depends(get_orchestrator)],
) -> WorkflowExecuteResponse:
    execution = await orchestrator.execute_workflow(
        db,
        workflow_key=workflow_key,
        payload=body.payload,
        run_id=body.run_id,
        entity_id=body.entity_id,
        event_type=body.event_type,
        idempotency_key=body.idempotency_key,
        is_synthetic=body.is_synthetic,
    )
    return WorkflowExecuteResponse(
        execution_id=execution.execution_id,
        run_id=execution.run_id,
        workflow_key=workflow_key,
        status=execution.status,
        external_execution_id=execution.external_execution_id,
        result=execution.result_payload or {},
        warnings=execution.warnings,
        errors=execution.errors,
        execution_metadata=execution.execution_metadata,
    )


@router.get(
    "/{workflow_key}/executions/{execution_id}",
    response_model=WorkflowExecutionSummary,
)
def get_workflow_execution(
    workflow_key: WorkflowKey,
    execution_id: str,
    db: Annotated[Session, Depends(get_db)],
) -> WorkflowExecutionSummary:
    execution = db.get(WorkflowExecution, execution_id)
    if execution is None or execution.workflow_key != workflow_key:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Execution '{execution_id}' for workflow '{workflow_key}' not found.",
        )
    return WorkflowExecutionSummary(
        execution_id=execution.execution_id,
        run_id=execution.run_id,
        workflow_key=execution.workflow_key,
        status=execution.status,
        external_execution_id=execution.external_execution_id,
        invoke_url_configured=execution.invoke_url_configured,
        http_status_code=execution.http_status_code,
        warnings=execution.warnings,
        errors=execution.errors,
        result_payload=execution.result_payload,
        started_at=execution.started_at,
        completed_at=execution.completed_at,
        created_at=execution.created_at,
    )

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_orchestrator
from app.db.models import AnalysisRun, WorkflowExecution
from app.db.session import get_db
from app.schemas.analyses import (
    AnalysisCreateRequest,
    AnalysisResultsResponse,
    AnalysisStatusResponse,
    WorkflowExecutionSummary,
)
from app.services.orchestrator import WorkflowOrchestrator

router = APIRouter(prefix="/analyses", tags=["Analyses"])


@router.post("", response_model=AnalysisStatusResponse, status_code=status.HTTP_201_CREATED)
async def create_analysis(
    body: AnalysisCreateRequest,
    db: Annotated[Session, Depends(get_db)],
    orchestrator: Annotated[WorkflowOrchestrator, Depends(get_orchestrator)],
) -> AnalysisStatusResponse:
    run, _created = orchestrator.create_or_get_analysis(
        db,
        entity_id=body.entity_id,
        scenario=body.scenario,
        is_synthetic=body.is_synthetic,
        idempotency_key=body.idempotency_key,
        input_payload=body.input_payload,
    )

    if body.trigger_workflow is not None:
        await orchestrator.execute_workflow(
            db,
            workflow_key=body.trigger_workflow,
            payload=body.input_payload,
            run_id=run.run_id,
            entity_id=run.entity_id,
            is_synthetic=run.is_synthetic,
            idempotency_key=(
                f"{body.idempotency_key}:{body.trigger_workflow}"
                if body.idempotency_key
                else None
            ),
        )
        db.refresh(run)

    return AnalysisStatusResponse(
        run_id=run.run_id,
        entity_id=run.entity_id,
        status=run.status,
        orchestration_mode=run.orchestration_mode,
        is_synthetic=run.is_synthetic,
        scenario=run.scenario,
        error_message=run.error_message,
        created_at=run.created_at,
        updated_at=run.updated_at,
    )


@router.get("/{run_id}", response_model=AnalysisStatusResponse)
def get_analysis_status(
    run_id: str,
    db: Annotated[Session, Depends(get_db)],
) -> AnalysisStatusResponse:
    run = db.get(AnalysisRun, run_id)
    if run is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Analysis run '{run_id}' not found.",
        )
    return AnalysisStatusResponse(
        run_id=run.run_id,
        entity_id=run.entity_id,
        status=run.status,
        orchestration_mode=run.orchestration_mode,
        is_synthetic=run.is_synthetic,
        scenario=run.scenario,
        error_message=run.error_message,
        created_at=run.created_at,
        updated_at=run.updated_at,
    )


@router.get("/{run_id}/results", response_model=AnalysisResultsResponse)
def get_analysis_results(
    run_id: str,
    db: Annotated[Session, Depends(get_db)],
) -> AnalysisResultsResponse:
    run = db.get(AnalysisRun, run_id)
    if run is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Analysis run '{run_id}' not found.",
        )
    executions = (
        db.execute(
            select(WorkflowExecution)
            .where(WorkflowExecution.run_id == run_id)
            .order_by(WorkflowExecution.created_at.asc())
        )
        .scalars()
        .all()
    )
    return AnalysisResultsResponse(
        run_id=run.run_id,
        entity_id=run.entity_id,
        status=run.status,
        is_synthetic=run.is_synthetic,
        orchestration_mode=run.orchestration_mode,
        executions=[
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
            for e in executions
        ],
    )

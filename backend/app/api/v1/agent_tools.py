from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import verify_service_api_key
from app.db.models import AnalysisRun, FundingSource, WorkflowExecution
from app.db.session import get_db
from app.schemas.agent_tools import (
    AgentContextResponse,
    FundingSourcesResponse,
    TreasuryActionSimulateRequest,
    TreasuryActionSimulateResponse,
    WorkflowEventCreateRequest,
    WorkflowEventResponse,
)
from app.services.orchestrator import record_audit_event

router = APIRouter(
    prefix="/agent-tools",
    tags=["AgentiQX Agent HTTP Tools"],
    dependencies=[Depends(verify_service_api_key)],
)


@router.get("/analysis-context/{run_id}", response_model=AgentContextResponse)
def get_analysis_context(
    run_id: str,
    db: Annotated[Session, Depends(get_db)],
) -> AgentContextResponse:
    run = db.get(AnalysisRun, run_id)
    if run is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Analysis run '{run_id}' not found.",
        )
    executions = (
        db.execute(
            select(WorkflowExecution).where(
                WorkflowExecution.run_id == run_id,
                WorkflowExecution.status == "completed",
            )
        )
        .scalars()
        .all()
    )
    completed = {e.workflow_key: (e.result_payload or {}) for e in executions}
    return AgentContextResponse(
        run_id=run.run_id,
        entity_id=run.entity_id,
        status=run.status,
        orchestration_mode=run.orchestration_mode,
        is_synthetic=run.is_synthetic,
        scenario=run.scenario,
        input_payload=run.input_payload,
        completed_workflows=completed,
    )


@router.get("/funding-sources/{entity_id}", response_model=FundingSourcesResponse)
def get_funding_sources(
    entity_id: str,
    db: Annotated[Session, Depends(get_db)],
) -> FundingSourcesResponse:
    """Return eligible funding sources from PostgreSQL for AgentiQX HTTP API Tools."""
    rows = (
        db.execute(
            select(FundingSource)
            .where(FundingSource.entity_id == entity_id, FundingSource.is_available.is_(True))
            .order_by(FundingSource.unit_cost.asc())
        )
        .scalars()
        .all()
    )
    if not rows:
        return FundingSourcesResponse(
            entity_id=entity_id,
            data_status="no_available_sources",
            sources=[],
            warnings=["No available funding sources found for this entity."],
        )
    return FundingSourcesResponse(
        entity_id=entity_id,
        data_status="ok",
        sources=[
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
                "requires_collateral": s.requires_collateral,
                "is_synthetic": s.is_synthetic,
            }
            for s in rows
        ],
        warnings=[],
    )


@router.post("/workflow-events", response_model=WorkflowEventResponse, status_code=status.HTTP_201_CREATED)
def record_workflow_event(
    body: WorkflowEventCreateRequest,
    db: Annotated[Session, Depends(get_db)],
) -> WorkflowEventResponse:
    entry = record_audit_event(
        db,
        run_id=body.run_id if db.get(AnalysisRun, body.run_id) else None,
        workflow_id=body.workflow_id,
        event_type=body.event_type,
        actor=body.actor,
        details={"message": body.message, "raw_run_id": body.run_id, **body.details},
    )
    db.commit()
    db.refresh(entry)
    return WorkflowEventResponse(
        event_id=entry.audit_id,
        run_id=body.run_id,
        workflow_id=body.workflow_id,
        event_type=body.event_type,
        recorded_at=entry.created_at,
    )


@router.post(
    "/treasury-actions/simulate",
    response_model=TreasuryActionSimulateResponse,
    status_code=status.HTTP_201_CREATED,
)
def simulate_treasury_action(
    body: TreasuryActionSimulateRequest,
    db: Annotated[Session, Depends(get_db)],
) -> TreasuryActionSimulateResponse:
    """Simulation-only endpoint: live banking execution is explicitly disabled."""
    entry = record_audit_event(
        db,
        run_id=body.run_id if db.get(AnalysisRun, body.run_id) else None,
        workflow_id="wf4",
        event_type="treasury_action_simulated_request",
        actor="agentiqx_service",
        new_state="simulated_pending_review",
        details={
            "entity_id": body.entity_id,
            "strategy_id": body.strategy_id,
            "action_type": body.action_type,
            "summary": body.summary,
            "parameters": body.parameters,
            "simulation_only": True,
            "live_execution_blocked": True,
        },
    )
    db.commit()
    return TreasuryActionSimulateResponse(
        action_id=entry.audit_id,
        run_id=body.run_id,
        entity_id=body.entity_id,
        simulation_only=True,
        live_execution_blocked=True,
        status="simulated_pending_review",
        warnings=["SIMULATION ONLY — live banking execution is disabled."],
    )

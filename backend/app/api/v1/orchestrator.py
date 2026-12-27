from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.agent_orchestrator import AgentOrchestrator, OrchestrationRequest
from app.agents.llm.ollama_provider import OllamaProvider
from app.agents.orchestration_models import OrchestrationRun
from app.core.config import Settings, get_settings
from app.core.jwt_auth import AuthenticatedUser, require_roles
from app.db.session import get_db

router = APIRouter(prefix="/orchestrator", tags=["Multi-Agent Orchestrator (Phase 7B-7)"])


def _serialize(row: OrchestrationRun) -> dict[str, Any]:
    return {
        "orchestration_run_id": row.orchestration_run_id,
        "correlation_id": row.correlation_id,
        "entity_id": row.entity_id,
        "mode": row.mode,
        "requested_by": row.requested_by,
        "requested_role": row.requested_role,
        "current_state": row.current_state,
        "stages": row.stages_json,
        "trace_ids": row.trace_ids_json,
        "error_stage": row.error_stage,
        "error_message": row.error_message,
        "simulation_only": row.simulation_only,
        "live_execution_permitted": row.live_execution_permitted,
        "is_synthetic": row.is_synthetic,
        "created_at": row.created_at.isoformat(),
        "updated_at": row.updated_at.isoformat(),
    }


@router.post("/analyze", status_code=status.HTTP_201_CREATED)
async def start_orchestration(
    body: OrchestrationRequest,
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
    user: Annotated[
        AuthenticatedUser,
        Depends(require_roles("treasury_analyst", "treasury_approver", "auditor", "admin")),
    ],
) -> dict[str, Any]:
    orch = AgentOrchestrator()
    provider = OllamaProvider(settings) if body.include_agent_explanations else None
    try:
        run = await orch.run_workflow(db=db, user=user, req=body, llm_provider=provider)
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    return _serialize(run)


@router.get("/runs")
def list_orchestration_runs(
    db: Annotated[Session, Depends(get_db)],
    entity_id: str | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
) -> list[dict[str, Any]]:
    stmt = select(OrchestrationRun)
    if entity_id:
        stmt = stmt.where(OrchestrationRun.entity_id == entity_id)
    rows = db.execute(stmt.order_by(OrchestrationRun.created_at.desc()).limit(limit)).scalars().all()
    return [_serialize(r) for r in rows]


@router.get("/runs/{run_id}")
def get_orchestration_run(
    run_id: str,
    db: Annotated[Session, Depends(get_db)],
) -> dict[str, Any]:
    row = db.get(OrchestrationRun, run_id)
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Orchestration run '{run_id}' not found.",
        )
    return _serialize(row)

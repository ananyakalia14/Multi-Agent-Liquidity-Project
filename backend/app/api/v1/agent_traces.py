from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.agents.tracing.trace_service import TraceService
from app.core.jwt_auth import AuthenticatedUser, require_roles
from app.db.session import get_db

router = APIRouter(
    prefix="/agents/traces",
    tags=["Agent Execution Traces (Admin)"],
    dependencies=[Depends(require_roles("admin"))],
)


@router.get("")
def list_agent_traces(
    db: Annotated[Session, Depends(get_db)],
    agent_id: str | None = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    _user: Annotated[AuthenticatedUser, Depends(require_roles("admin"))] = None,  # type: ignore[assignment]
) -> list[dict[str, Any]]:
    rows = TraceService.list_traces(db, limit=limit, agent_id=agent_id)
    return [
        {
            "trace_id": t.trace_id,
            "agent_id": t.agent_id,
            "run_id": t.run_id,
            "entity_id": t.entity_id,
            "user_id": t.user_id,
            "user_role": t.user_role,
            "correlation_id": t.correlation_id,
            "status": t.status,
            "iterations": t.iterations,
            "tool_calls_count": t.tool_calls_count,
            "error_code": t.error_code,
            "error_message": t.error_message,
            "started_at": t.started_at.isoformat(),
            "completed_at": t.completed_at.isoformat() if t.completed_at else None,
        }
        for t in rows
    ]


@router.get("/{trace_id}")
def get_agent_trace_detail(
    trace_id: str,
    db: Annotated[Session, Depends(get_db)],
) -> dict[str, Any]:
    trace = TraceService.get_trace_with_events(db, trace_id)
    if trace is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Agent trace '{trace_id}' not found.",
        )
    return {
        "trace_id": trace.trace_id,
        "agent_id": trace.agent_id,
        "run_id": trace.run_id,
        "entity_id": trace.entity_id,
        "user_id": trace.user_id,
        "user_role": trace.user_role,
        "correlation_id": trace.correlation_id,
        "status": trace.status,
        "iterations": trace.iterations,
        "tool_calls_count": trace.tool_calls_count,
        "error_code": trace.error_code,
        "error_message": trace.error_message,
        "started_at": trace.started_at.isoformat(),
        "completed_at": trace.completed_at.isoformat() if trace.completed_at else None,
        "events": [
            {
                "event_sequence": e.event_sequence,
                "event_type": e.event_type,
                "timestamp": e.timestamp.isoformat(),
                "duration_ms": e.duration_ms,
                "tool_name": e.tool_name,
                "status": e.status,
                "error_info": e.error_info,
                "metadata": e.metadata_json,
            }
            for e in trace.events
        ],
    }

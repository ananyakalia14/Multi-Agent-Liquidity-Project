from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from typing import Annotated, Any, Literal
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.jwt_auth import (
    AuthenticatedUser,
    UserRole,
    create_access_token,
    require_roles,
)
from app.db.models import ApprovalRequest, AuditLog, FundingStrategy, TreasuryAction
from app.db.session import get_db
from app.services.orchestrator import record_audit_event

router = APIRouter(tags=["Treasury Governance & Approvals"])


class TokenIssueRequest(BaseModel):
    username: str = Field(..., min_length=1, max_length=128)
    role: UserRole = "treasury_analyst"
    password: str | None = Field(default=None, max_length=1024)


class SignupRequest(BaseModel):
    email: str = Field(..., min_length=3, max_length=254)
    password: str = Field(..., min_length=8, max_length=1024)
    role: Literal["treasury_analyst", "treasury_approver", "auditor"]


@router.post("/auth/signup", status_code=201)
async def signup(body: SignupRequest, settings: Annotated[Settings, Depends(get_settings)]):
    if settings.app_env.lower() != "production":
        raise HTTPException(503, "Hosted Supabase Auth is required for signup.")
    from app.core.cloud_auth import signup_cloud
    return await signup_cloud(body.email, body.password, body.role, settings)


@router.get("/auth/me")
def auth_me(user: Annotated[AuthenticatedUser, Depends(require_roles("treasury_analyst", "treasury_approver", "auditor", "admin"))]):
    return {"username": user.username, "role": user.role}


class ApprovalDecisionRequest(BaseModel):
    decision: Literal["approved", "rejected"]
    decision_notes: str | None = Field(default=None, max_length=1000)


class SimulateTreasuryActionRequest(BaseModel):
    approval_id: str = Field(..., min_length=1, max_length=128)
    action_type: str = Field(default="funding_draw_simulation", max_length=64)


@router.post("/auth/token")
async def issue_dev_token(
    body: TokenIssueRequest,
    settings: Annotated[Settings, Depends(get_settings)],
) -> dict[str, str]:
    """Use Supabase Auth in production; issue local test JWTs only outside production."""
    if settings.app_env.lower() == "production":
        from app.core.cloud_auth import login_cloud
        return await login_cloud(body.username.strip(), body.password, settings)
    if not settings.jwt_secret_key:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="JWT_SECRET_KEY is not configured.",
        )
    token = create_access_token(
        username=body.username,
        role=body.role,
        secret_key=settings.jwt_secret_key,
        expires_minutes=settings.jwt_access_token_expire_minutes,
    )
    return {
        "access_token": token,
        "token_type": "bearer",
        "username": body.username,
        "role": body.role,
    }


@router.get("/approvals/{approval_id}")
def get_approval_detail(
    approval_id: str,
    db: Annotated[Session, Depends(get_db)],
) -> dict[str, Any]:
    apr = db.get(ApprovalRequest, approval_id)
    if apr is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Approval request '{approval_id}' not found.",
        )
    return {
        "approval_id": apr.approval_id,
        "run_id": apr.run_id,
        "entity_id": apr.entity_id,
        "strategy_id": apr.strategy_id,
        "status": apr.status,
        "approval_ref": apr.approval_ref,
        "requested_by": apr.requested_by,
        "decided_by": apr.decided_by,
        "decision_notes": apr.decision_notes,
        "decided_at": apr.decided_at.isoformat() if apr.decided_at else None,
        "is_synthetic": apr.is_synthetic,
    }


@router.post("/approvals/{approval_id}/decision")
def decide_approval(
    approval_id: str,
    body: ApprovalDecisionRequest,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[AuthenticatedUser, Depends(require_roles("treasury_approver", "admin"))],
) -> dict[str, Any]:
    """Record human approval/rejection using JWT identity (never trusts payload approved_by)."""
    apr = db.get(ApprovalRequest, approval_id)
    if apr is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Approval request '{approval_id}' not found.",
        )
    if apr.status != "pending":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Approval '{approval_id}' is already finalized with status '{apr.status}'.",
        )
    # Separation of duties: requester cannot approve/reject their own request.
    if apr.requested_by == user.username:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Separation of duties violation: requester cannot decide their own approval.",
        )

    previous_status = apr.status
    apr.status = body.decision
    apr.decided_by = user.username
    apr.decision_notes = body.decision_notes
    apr.decided_at = datetime.now(timezone.utc)
    if not apr.approval_ref:
        apr.approval_ref = f"APR-REF-{uuid4().hex[:10].upper()}"

    record_audit_event(
        db,
        run_id=apr.run_id,
        workflow_id="wf4",
        approval_reference=apr.approval_ref,
        event_type=f"approval_{body.decision}",
        actor=user.username,
        previous_state=previous_status,
        new_state=body.decision,
        details={
            "approval_id": apr.approval_id,
            "role": user.role,
            "notes": body.decision_notes,
        },
    )
    db.commit()
    db.refresh(apr)
    return {
        "approval_id": apr.approval_id,
        "approval_ref": apr.approval_ref,
        "status": apr.status,
        "decided_by": apr.decided_by,
        "decided_at": apr.decided_at.isoformat() if apr.decided_at else None,
        "approval_verified": True,
    }


@router.post("/treasury/actions/simulate", status_code=status.HTTP_201_CREATED)
def simulate_approved_treasury_action(
    body: SimulateTreasuryActionRequest,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[
        AuthenticatedUser,
        Depends(require_roles("treasury_analyst", "treasury_approver", "admin")),
    ],
) -> dict[str, Any]:
    """Create a simulation-only treasury action ONLY after backend-verified approval."""
    apr = db.get(ApprovalRequest, body.approval_id)
    if apr is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Approval request '{body.approval_id}' not found.",
        )
    if apr.status != "approved":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Cannot simulate action: approval status is '{apr.status}' (must be 'approved').",
        )

    # Idempotency: return existing simulated action for same approval_id
    existing = (
        db.execute(
            select(TreasuryAction).where(TreasuryAction.approval_id == apr.approval_id)
        )
        .scalars()
        .first()
    )
    if existing is not None:
        return {
            "action_id": existing.action_id,
            "run_id": existing.run_id,
            "approval_id": existing.approval_id,
            "simulation_status": existing.simulation_status,
            "simulation_only": True,
            "live_execution_permitted": False,
            "idempotent_replay": True,
        }

    strat = db.get(FundingStrategy, apr.strategy_id) if apr.strategy_id else None
    total_amt = (
        (strat.required_funding - strat.unmet_requirement) if strat else Decimal("0.00")
    )
    action = TreasuryAction(
        run_id=apr.run_id,
        entity_id=apr.entity_id,
        strategy_id=apr.strategy_id,
        approval_id=apr.approval_id,
        action_type=body.action_type,
        total_amount=total_amt,
        currency=strat.currency if strat else "USD",
        simulation_status="simulated",
        simulation_only=True,
        live_execution_permitted=False,
        actions_json=strat.allocations_json if strat else [],
        is_synthetic=apr.is_synthetic,
    )
    db.add(action)
    db.flush()

    record_audit_event(
        db,
        run_id=apr.run_id,
        workflow_id="wf4",
        action_id=action.action_id,
        approval_reference=apr.approval_ref,
        event_type="treasury_action_simulated",
        actor=user.username,
        previous_state="approved",
        new_state="simulated",
        details={
            "simulation_only": True,
            "live_execution_permitted": False,
            "approved_by": apr.decided_by,
        },
    )
    db.commit()
    return {
        "action_id": action.action_id,
        "run_id": action.run_id,
        "approval_id": action.approval_id,
        "approval_ref": apr.approval_ref,
        "approved_by": apr.decided_by,
        "simulation_status": "simulated",
        "simulation_only": True,
        "live_execution_permitted": False,
        "idempotent_replay": False,
    }


@router.get("/audit-logs")
def list_audit_logs(
    db: Annotated[Session, Depends(get_db)],
    run_id: str | None = None,
    workflow_id: str | None = None,
    limit: int = 200,
) -> list[dict[str, Any]]:
    stmt = select(AuditLog)
    if run_id:
        stmt = stmt.where(AuditLog.run_id == run_id)
    if workflow_id:
        stmt = stmt.where(AuditLog.workflow_id == workflow_id)
    rows = db.execute(stmt.order_by(AuditLog.created_at.desc()).limit(limit)).scalars().all()
    return [
        {
            "audit_id": r.audit_id,
            "run_id": r.run_id,
            "workflow_id": r.workflow_id,
            "action_id": r.action_id,
            "approval_reference": r.approval_reference,
            "event_type": r.event_type,
            "actor": r.actor,
            "previous_state": r.previous_state,
            "new_state": r.new_state,
            "details": r.details,
            "created_at": r.created_at.isoformat(),
        }
        for r in rows
    ]

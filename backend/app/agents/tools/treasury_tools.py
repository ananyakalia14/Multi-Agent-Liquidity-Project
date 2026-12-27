from __future__ import annotations

from decimal import Decimal
from typing import Any

from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.tools.liquidity_tools import EntityScopeError
from app.agents.tools.tool_registry import RegisteredTool, ToolRegistry
from app.db.models import ApprovalRequest, AuditLog, FundingStrategy, TreasuryAction
from app.services.orchestrator import record_audit_event


def _check_entity(requested: str, authorised: str) -> None:
    if requested.strip() != authorised:
        raise EntityScopeError(
            f"Access denied: entity '{requested}' is outside authorised scope '{authorised}'."
        )


class EntityOnlyArgs(BaseModel):
    entity_id: str = Field(..., min_length=1, max_length=128)


class ApprovalIdArgs(BaseModel):
    entity_id: str = Field(..., min_length=1, max_length=128)
    approval_id: str = Field(..., min_length=1, max_length=128)


class PrepareActionArgs(BaseModel):
    entity_id: str = Field(..., min_length=1, max_length=128)
    strategy_id: str = Field(..., min_length=1, max_length=128)
    notes: str | None = Field(default=None, max_length=500)


class SimulateApprovedArgs(BaseModel):
    entity_id: str = Field(..., min_length=1, max_length=128)
    approval_id: str = Field(..., min_length=1, max_length=128)
    action_type: str = Field(default="funding_draw_simulation", max_length=64)


def build_treasury_tool_registry(
    *,
    db: Session,
    authorised_entity_id: str,
    authenticated_user: str,
    authenticated_role: str,
    allow_proposal_creation: bool = False,
    allow_simulation_execution: bool = False,
) -> ToolRegistry:
    """Build an isolated WF4 ToolRegistry.

    SECURITY INVARIANT: There is NO tool to approve or reject an approval request.
    Human approvers MUST decide via the authenticated JWT endpoint.
    """
    reg = ToolRegistry()

    def get_treasury_actions(entity_id: str) -> dict[str, Any]:
        _check_entity(entity_id, authorised_entity_id)
        rows = (
            db.execute(
                select(TreasuryAction)
                .where(TreasuryAction.entity_id == authorised_entity_id)
                .order_by(TreasuryAction.created_at.desc())
                .limit(25)
            )
            .scalars()
            .all()
        )
        return {
            "status": "ok" if rows else "not_found",
            "entity_id": authorised_entity_id,
            "action_count": len(rows),
            "actions": [
                {
                    "action_id": a.action_id,
                    "run_id": a.run_id,
                    "strategy_id": a.strategy_id,
                    "approval_id": a.approval_id,
                    "action_type": a.action_type,
                    "total_amount": str(a.total_amount),
                    "currency": a.currency,
                    "simulation_status": a.simulation_status,
                    "simulation_only": a.simulation_only,
                    "live_execution_permitted": a.live_execution_permitted,
                }
                for a in rows
            ],
        }

    def get_pending_approvals(entity_id: str) -> dict[str, Any]:
        _check_entity(entity_id, authorised_entity_id)
        rows = (
            db.execute(
                select(ApprovalRequest)
                .where(
                    ApprovalRequest.entity_id == authorised_entity_id,
                    ApprovalRequest.status == "pending",
                )
                .order_by(ApprovalRequest.created_at.desc())
            )
            .scalars()
            .all()
        )
        return {
            "status": "ok",
            "entity_id": authorised_entity_id,
            "pending_count": len(rows),
            "approvals": [
                {
                    "approval_id": r.approval_id,
                    "run_id": r.run_id,
                    "strategy_id": r.strategy_id,
                    "requested_by": r.requested_by,
                    "status": r.status,
                }
                for r in rows
            ],
        }

    def get_approval_status(entity_id: str, approval_id: str) -> dict[str, Any]:
        _check_entity(entity_id, authorised_entity_id)
        apr = db.get(ApprovalRequest, approval_id)
        if apr is None:
            return {"status": "not_found", "approval_id": approval_id}
        _check_entity(apr.entity_id, authorised_entity_id)
        audits = (
            db.execute(
                select(AuditLog)
                .where(AuditLog.run_id == apr.run_id, AuditLog.workflow_id == "wf4")
                .order_by(AuditLog.created_at.desc())
                .limit(10)
            )
            .scalars()
            .all()
        )
        return {
            "status": "ok",
            "approval_id": apr.approval_id,
            "run_id": apr.run_id,
            "entity_id": apr.entity_id,
            "strategy_id": apr.strategy_id,
            "approval_status": apr.status,
            "approval_ref": apr.approval_ref,
            "requested_by": apr.requested_by,
            "decided_by": apr.decided_by,
            "decision_notes": apr.decision_notes,
            "decided_at": apr.decided_at.isoformat() if apr.decided_at else None,
            "audit_events": [
                {
                    "audit_id": ev.audit_id,
                    "event_type": ev.event_type,
                    "actor": ev.actor,
                    "previous_state": ev.previous_state,
                    "new_state": ev.new_state,
                }
                for ev in audits
            ],
        }

    def validate_treasury_action(entity_id: str, approval_id: str) -> dict[str, Any]:
        _check_entity(entity_id, authorised_entity_id)
        apr = db.get(ApprovalRequest, approval_id)
        if apr is None:
            return {"valid": False, "reasons": [f"Approval '{approval_id}' not found."]}
        _check_entity(apr.entity_id, authorised_entity_id)
        reasons: list[str] = []
        if apr.status != "approved":
            reasons.append(f"Approval status is '{apr.status}' (must be 'approved').")
        if not apr.decided_by:
            reasons.append("Missing backend-verified decided_by identity.")
        if apr.decided_by and apr.decided_by == apr.requested_by:
            reasons.append("Separation of duties violation: requester cannot approve own request.")
        if apr.strategy_id:
            strat = db.get(FundingStrategy, apr.strategy_id)
            if strat is None:
                reasons.append(f"Referenced strategy '{apr.strategy_id}' not found.")
            elif not strat.feasible:
                reasons.append("Referenced strategy is infeasible and requires escalation.")
        return {
            "valid": len(reasons) == 0,
            "approval_id": apr.approval_id,
            "approval_status": apr.status,
            "simulation_only": True,
            "live_execution_permitted": False,
            "reasons": reasons,
        }

    reg.register(
        RegisteredTool(
            name="get_treasury_actions",
            description="Retrieve simulation-only treasury action records for the authorised entity.",
            args_schema=EntityOnlyArgs,
            func=get_treasury_actions,
        )
    )
    reg.register(
        RegisteredTool(
            name="get_pending_approvals",
            description="List pending treasury approval requests for the authorised entity.",
            args_schema=EntityOnlyArgs,
            func=get_pending_approvals,
        )
    )
    reg.register(
        RegisteredTool(
            name="get_approval_status",
            description="Retrieve approval status, decision metadata, and WF4 audit trail for an approval_id.",
            args_schema=ApprovalIdArgs,
            func=get_approval_status,
        )
    )
    reg.register(
        RegisteredTool(
            name="validate_treasury_action",
            description="Deterministically validate whether an approval_id satisfies governance rules for simulation.",
            args_schema=ApprovalIdArgs,
            func=validate_treasury_action,
        )
    )

    if allow_proposal_creation and authenticated_role != "auditor":
        def prepare_treasury_action(
            entity_id: str,
            strategy_id: str,
            notes: str | None = None,
        ) -> dict[str, Any]:
            _check_entity(entity_id, authorised_entity_id)
            strat = db.get(FundingStrategy, strategy_id)
            if strat is None:
                return {"status": "not_found", "error": f"Strategy '{strategy_id}' not found."}
            _check_entity(strat.entity_id, authorised_entity_id)

            # Idempotency: return existing pending request for the same strategy
            existing = (
                db.execute(
                    select(ApprovalRequest).where(
                        ApprovalRequest.strategy_id == strategy_id,
                        ApprovalRequest.status == "pending",
                    )
                )
                .scalars()
                .first()
            )
            if existing is not None:
                return {
                    "status": "ok",
                    "approval_id": existing.approval_id,
                    "strategy_id": existing.strategy_id,
                    "approval_status": existing.status,
                    "requested_by": existing.requested_by,
                    "idempotent_replay": True,
                }

            apr = ApprovalRequest(
                run_id=strat.run_id,
                entity_id=authorised_entity_id,
                strategy_id=strat.strategy_id,
                status="pending",
                requested_by=authenticated_user,  # strictly from JWT context!
                decision_notes=notes,
                is_synthetic=strat.is_synthetic,
            )
            db.add(apr)
            db.flush()
            record_audit_event(
                db,
                run_id=strat.run_id,
                workflow_id="wf4",
                event_type="approval_requested",
                actor=authenticated_user,
                previous_state=None,
                new_state="pending",
                details={"approval_id": apr.approval_id, "strategy_id": strat.strategy_id},
            )
            db.commit()
            return {
                "status": "ok",
                "approval_id": apr.approval_id,
                "run_id": apr.run_id,
                "strategy_id": apr.strategy_id,
                "approval_status": "pending",
                "requested_by": authenticated_user,
                "idempotent_replay": False,
                "note": "Pending human approval; agent cannot approve its own request.",
            }

        reg.register(
            RegisteredTool(
                name="prepare_treasury_action",
                description="Create a pending human approval request for a strategy_id. Never approves the request.",
                args_schema=PrepareActionArgs,
                func=prepare_treasury_action,
            )
        )

    if allow_simulation_execution and authenticated_role != "auditor":
        def simulate_approved_action(
            entity_id: str,
            approval_id: str,
            action_type: str = "funding_draw_simulation",
        ) -> dict[str, Any]:
            _check_entity(entity_id, authorised_entity_id)
            check = validate_treasury_action(entity_id, approval_id)
            if not check["valid"]:
                return {
                    "status": "blocked",
                    "approval_id": approval_id,
                    "reasons": check["reasons"],
                    "simulation_only": True,
                    "live_execution_permitted": False,
                }
            apr = db.get(ApprovalRequest, approval_id)
            assert apr is not None

            existing = (
                db.execute(select(TreasuryAction).where(TreasuryAction.approval_id == apr.approval_id))
                .scalars()
                .first()
            )
            if existing is not None:
                return {
                    "status": "ok",
                    "action_id": existing.action_id,
                    "approval_id": existing.approval_id,
                    "simulation_status": existing.simulation_status,
                    "simulation_only": True,
                    "live_execution_permitted": False,
                    "idempotent_replay": True,
                }

            strat = db.get(FundingStrategy, apr.strategy_id) if apr.strategy_id else None
            total_amt = (strat.required_funding - strat.unmet_requirement) if strat else Decimal("0.00")
            action = TreasuryAction(
                run_id=apr.run_id,
                entity_id=authorised_entity_id,
                strategy_id=apr.strategy_id,
                approval_id=apr.approval_id,
                action_type=action_type,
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
                actor=authenticated_user,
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
                "status": "ok",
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

        reg.register(
            RegisteredTool(
                name="simulate_approved_action",
                description="Simulate an action ONLY after backend-verified human approval. Live banking execution is disabled.",
                args_schema=SimulateApprovedArgs,
                func=simulate_approved_action,
            )
        )

    return reg

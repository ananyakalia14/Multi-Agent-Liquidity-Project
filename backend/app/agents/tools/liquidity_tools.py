from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.tools.tool_registry import RegisteredTool, ToolRegistry
from app.db.models import AuditLog, BankAccount, LiquidityPosition
from app.schemas.reconciliation import ReconciliationRunRequest
from app.services.reconciliation_engine import (
    get_reconciliation_report,
    run_reconciliation,
)


class EntityScopeError(PermissionError):
    """Raised when a tool call attempts to access an unauthorised entity."""


class GetLiquidityPositionArgs(BaseModel):
    entity_id: str = Field(..., min_length=1, max_length=128)
    as_of_date: str | None = Field(default=None, description="Optional ISO date YYYY-MM-DD")


class RunReconciliationArgs(BaseModel):
    entity_id: str = Field(..., min_length=1, max_length=128)
    as_of_date: str | None = Field(default=None, description="Optional ISO date YYYY-MM-DD")
    currency: str = Field(default="USD", min_length=3, max_length=3)


class GetReconciliationByRunArgs(BaseModel):
    run_id: str = Field(..., min_length=1, max_length=128)


def _check_entity(requested: str, authorised: str) -> None:
    if requested.strip() != authorised:
        raise EntityScopeError(
            f"Access denied: entity '{requested}' is outside authorised scope '{authorised}'."
        )


def _parse_optional_date(value: str | None) -> date | None:
    if value is None:
        return None
    cleaned = value.strip()
    if not cleaned or cleaned.lower() in {"null", "none", "undefined", "n/a", "latest"}:
        return None
    return date.fromisoformat(cleaned.split("T", 1)[0])


def build_liquidity_tool_registry(
    *,
    db: Session,
    authorised_entity_id: str,
    allow_reconciliation_execution: bool = False,
) -> ToolRegistry:
    """Build an isolated ToolRegistry backed strictly by existing WF1 services."""
    reg = ToolRegistry()

    def get_liquidity_position(entity_id: str, as_of_date: str | None = None) -> dict[str, Any]:
        _check_entity(entity_id, authorised_entity_id)
        accounts = (
            db.execute(
                select(BankAccount)
                .where(BankAccount.entity_id == authorised_entity_id)
                .order_by(BankAccount.account_id.asc())
            )
            .scalars()
            .all()
        )
        pos_stmt = select(LiquidityPosition).where(
            LiquidityPosition.entity_id == authorised_entity_id
        )
        parsed_date = _parse_optional_date(as_of_date)
        if parsed_date is not None:
            pos_stmt = pos_stmt.where(LiquidityPosition.as_of_date == parsed_date)
        latest_pos = (
            db.execute(pos_stmt.order_by(LiquidityPosition.as_of_date.desc()))
            .scalars()
            .first()
        )
        if not accounts and latest_pos is None:
            return {
                "status": "no_data",
                "entity_id": authorised_entity_id,
                "message": "No bank accounts or liquidity positions found for this entity.",
            }
        currency = accounts[0].currency if accounts else (latest_pos.currency if latest_pos else "USD")
        total_current = sum((a.current_balance for a in accounts), start=Decimal("0.00"))
        return {
            "status": "ok",
            "entity_id": authorised_entity_id,
            "currency": currency,
            "is_synthetic": any(a.is_synthetic for a in accounts),
            "total_available_liquidity": str(total_current),
            "account_count": len(accounts),
            "accounts": [
                {
                    "account_id": a.account_id,
                    "account_name": a.account_name,
                    "account_type": a.account_type,
                    "currency": a.currency,
                    "opening_balance": str(a.opening_balance),
                    "current_balance": str(a.current_balance),
                }
                for a in accounts
            ],
            "latest_daily_position": (
                {
                    "as_of_date": str(latest_pos.as_of_date),
                    "opening_balance": str(latest_pos.opening_balance),
                    "total_inflows": str(latest_pos.total_inflows),
                    "total_outflows": str(latest_pos.total_outflows),
                    "net_flow": str(latest_pos.net_flow),
                    "closing_balance": str(latest_pos.closing_balance),
                    "data_quality_status": latest_pos.data_quality_status,
                }
                if latest_pos
                else None
            ),
        }

    def get_reconciliation_report_tool(run_id: str) -> dict[str, Any]:
        report = get_reconciliation_report(db, run_id)
        if report is None:
            return {"status": "not_found", "run_id": run_id, "message": "Reconciliation report not found."}
        _check_entity(report.entity_id, authorised_entity_id)
        return {"status": "ok", "report": report.model_dump(mode="json")}

    def get_reconciliation_exceptions_tool(run_id: str) -> dict[str, Any]:
        report = get_reconciliation_report(db, run_id)
        if report is None:
            return {"status": "not_found", "run_id": run_id, "exceptions": []}
        _check_entity(report.entity_id, authorised_entity_id)
        return {
            "status": "ok",
            "run_id": run_id,
            "exception_count": len(report.exceptions),
            "exceptions": [e.model_dump(mode="json") for e in report.exceptions],
        }

    def get_liquidity_summary(entity_id: str, as_of_date: str | None = None) -> dict[str, Any]:
        _check_entity(entity_id, authorised_entity_id)
        position = get_liquidity_position(entity_id, as_of_date=as_of_date)
        latest_audit = (
            db.execute(
                select(AuditLog)
                .where(
                    AuditLog.workflow_id == "wf1",
                    AuditLog.event_type == "wf1_reconciliation_completed",
                )
                .order_by(AuditLog.created_at.desc())
            )
            .scalars()
            .first()
        )
        latest_recon = None
        if latest_audit and latest_audit.details.get("entity_id") == authorised_entity_id:
            latest_recon = {
                "run_id": latest_audit.details.get("run_id"),
                "reconciliation_status": latest_audit.details.get("reconciliation_status"),
                "projected_closing_balance": latest_audit.details.get("projected_closing_balance"),
                "reconciliation_variance": latest_audit.details.get("reconciliation_variance"),
                "duplicate_transaction_count": latest_audit.details.get("duplicate_transaction_count"),
            }
        return {
            "status": "ok",
            "position": position,
            "latest_reconciliation": latest_recon,
        }

    reg.register(
        RegisteredTool(
            name="get_liquidity_position",
            description="Retrieve verified account-level and aggregate liquidity position for the authorised entity.",
            args_schema=GetLiquidityPositionArgs,
            func=get_liquidity_position,
        )
    )
    reg.register(
        RegisteredTool(
            name="get_reconciliation_report",
            description="Retrieve an existing WF1 reconciliation report by run_id.",
            args_schema=GetReconciliationByRunArgs,
            func=get_reconciliation_report_tool,
        )
    )
    reg.register(
        RegisteredTool(
            name="get_reconciliation_exceptions",
            description="Retrieve exceptions (duplicates, unmatched, currency mismatches, variances) for a reconciliation run_id.",
            args_schema=GetReconciliationByRunArgs,
            func=get_reconciliation_exceptions_tool,
        )
    )
    reg.register(
        RegisteredTool(
            name="get_liquidity_summary",
            description="Retrieve a consolidated summary combining current liquidity position and latest WF1 reconciliation.",
            args_schema=GetLiquidityPositionArgs,
            func=get_liquidity_summary,
        )
    )

    if allow_reconciliation_execution:
        def run_liquidity_reconciliation(
            entity_id: str,
            as_of_date: str | None = None,
            currency: str = "USD",
        ) -> dict[str, Any]:
            _check_entity(entity_id, authorised_entity_id)
            req = ReconciliationRunRequest(
                entity_id=authorised_entity_id,
                as_of_date=_parse_optional_date(as_of_date),
                currency=currency.upper(),
                is_synthetic=True,
            )
            report = run_reconciliation(db, req)
            return {"status": "ok", "report": report.model_dump(mode="json")}

        reg.register(
            RegisteredTool(
                name="run_liquidity_reconciliation",
                description=(
                    "Execute the authoritative WF1 financial reconciliation engine and persist the result. "
                    "Use ONLY when the user explicitly requests running reconciliation."
                ),
                args_schema=RunReconciliationArgs,
                func=run_liquidity_reconciliation,
            )
        )

    return reg

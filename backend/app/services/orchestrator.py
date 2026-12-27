from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.db.models import AnalysisRun, AuditLog, Entity, WorkflowExecution
from app.integrations.agentiqx.client import AgentiQXClient
from app.integrations.agentiqx.errors import AgentiQXError
from app.schemas.envelopes import WorkflowKey


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def ensure_entity(
    db: Session,
    entity_id: str,
    *,
    is_synthetic: bool = True,
) -> Entity:
    entity = db.get(Entity, entity_id)
    if entity is None:
        entity = Entity(
            entity_id=entity_id,
            name=entity_id,
            base_currency="USD",
            is_synthetic=is_synthetic,
        )
        db.add(entity)
        db.flush()
    return entity


def record_audit_event(
    db: Session,
    *,
    event_type: str,
    actor: str = "system",
    run_id: str | None = None,
    workflow_id: str | None = None,
    action_id: str | None = None,
    approval_reference: str | None = None,
    previous_state: str | None = None,
    new_state: str | None = None,
    details: dict[str, Any] | None = None,
) -> AuditLog:
    entry = AuditLog(
        run_id=run_id,
        workflow_id=workflow_id,
        action_id=action_id,
        approval_reference=approval_reference,
        event_type=event_type,
        actor=actor,
        previous_state=previous_state,
        new_state=new_state,
        details=details or {},
    )
    db.add(entry)
    db.flush()
    return entry


class WorkflowOrchestrator:
    """Coordinates analysis runs and persists honest AgentiQX execution outcomes."""

    def __init__(self, settings: Settings, agentiqx_client: AgentiQXClient) -> None:
        self._settings = settings
        self._client = agentiqx_client

    def create_or_get_analysis(
        self,
        db: Session,
        *,
        entity_id: str,
        scenario: str | None = "normal",
        is_synthetic: bool = True,
        idempotency_key: str | None = None,
        input_payload: dict[str, Any] | None = None,
    ) -> tuple[AnalysisRun, bool]:
        if idempotency_key:
            existing = db.execute(
                select(AnalysisRun).where(AnalysisRun.idempotency_key == idempotency_key)
            ).scalar_one_or_none()
            if existing is not None:
                return existing, False

        ensure_entity(db, entity_id, is_synthetic=is_synthetic)
        run = AnalysisRun(
            entity_id=entity_id,
            status="created",
            orchestration_mode=self._settings.orchestration_mode,
            scenario=scenario,
            is_synthetic=is_synthetic,
            idempotency_key=idempotency_key,
            input_payload=input_payload or {},
        )
        db.add(run)
        db.flush()

        record_audit_event(
            db,
            run_id=run.run_id,
            event_type="analysis_created",
            actor="liquidityos_backend",
            previous_state=None,
            new_state="created",
            details={
                "entity_id": entity_id,
                "scenario": scenario,
                "is_synthetic": is_synthetic,
                "orchestration_mode": run.orchestration_mode,
            },
        )
        db.commit()
        db.refresh(run)
        return run, True

    async def execute_workflow(
        self,
        db: Session,
        *,
        workflow_key: WorkflowKey,
        payload: dict[str, Any],
        run_id: str | None = None,
        entity_id: str = "BANK-DEMO-001",
        event_type: str | None = None,
        idempotency_key: str | None = None,
        is_synthetic: bool = True,
    ) -> WorkflowExecution:
        # Enforce idempotency on repeated submissions.
        if idempotency_key:
            existing_exec = db.execute(
                select(WorkflowExecution).where(
                    WorkflowExecution.idempotency_key == idempotency_key
                )
            ).scalar_one_or_none()
            if existing_exec is not None:
                return existing_exec

        if run_id:
            run = db.get(AnalysisRun, run_id)
            if run is None:
                ensure_entity(db, entity_id, is_synthetic=is_synthetic)
                run = AnalysisRun(
                    run_id=run_id,
                    entity_id=entity_id,
                    status="created",
                    orchestration_mode=self._settings.orchestration_mode,
                    is_synthetic=is_synthetic,
                    input_payload=payload,
                )
                db.add(run)
                db.flush()
        else:
            run, _ = self.create_or_get_analysis(
                db,
                entity_id=entity_id,
                is_synthetic=is_synthetic,
                input_payload=payload,
            )

        wf_cfg = self._client.get_workflow_configuration(workflow_key)
        execution = WorkflowExecution(
            run_id=run.run_id,
            workflow_key=workflow_key,
            flow_id=wf_cfg.flow_id or None,
            invoke_url_configured=wf_cfg.is_ready,
            idempotency_key=idempotency_key,
            status="running",
            request_payload=payload,
            started_at=_utcnow(),
        )
        db.add(execution)
        previous_run_status = run.status
        run.status = "running"
        db.flush()

        record_audit_event(
            db,
            run_id=run.run_id,
            workflow_id=workflow_key,
            event_type="workflow_execution_started",
            actor="liquidityos_backend",
            previous_state=previous_run_status,
            new_state="running",
            details={
                "execution_id": execution.execution_id,
                "invoke_url_configured": wf_cfg.is_ready,
                "flow_id_configured": bool(wf_cfg.flow_id),
            },
        )
        db.commit()

        try:
            response_env, http_status, ext_id = await self._client.invoke_workflow(
                workflow_key=workflow_key,
                payload=payload,
                run_id=run.run_id,
                entity_id=run.entity_id,
                event_type=event_type,
                idempotency_key=idempotency_key,
            )
            execution.status = response_env.status
            execution.http_status_code = http_status
            execution.external_execution_id = ext_id
            execution.result_payload = response_env.result
            execution.warnings = list(response_env.warnings)
            execution.errors = [err.model_dump() for err in response_env.errors]
            execution.execution_metadata = dict(response_env.execution_metadata)
            if response_env.status in ("completed", "failed", "timeout"):
                execution.completed_at = _utcnow()
            run.status = (
                "completed"
                if response_env.status == "completed"
                else ("running" if response_env.status in ("queued", "running") else response_env.status)
            )
        except AgentiQXError as exc:
            failure_env = self._client.handle_workflow_error(
                exc, run_id=run.run_id, workflow_key=workflow_key
            )
            execution.status = failure_env.status
            execution.http_status_code = exc.http_status_code
            execution.errors = [err.model_dump() for err in failure_env.errors]
            execution.completed_at = _utcnow()
            run.status = failure_env.status
            run.error_message = exc.message

        record_audit_event(
            db,
            run_id=run.run_id,
            workflow_id=workflow_key,
            event_type="workflow_execution_finished",
            actor="liquidityos_backend",
            previous_state="running",
            new_state=execution.status,
            details={
                "execution_id": execution.execution_id,
                "http_status_code": execution.http_status_code,
                "external_execution_id": execution.external_execution_id,
                "error_count": len(execution.errors),
            },
        )
        db.commit()
        db.refresh(execution)
        return execution

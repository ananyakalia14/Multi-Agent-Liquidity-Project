from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from sqlalchemy import JSON, Boolean, DateTime, Index, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base

FlexibleJSON = JSON().with_variant(JSONB(), "postgresql")


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _new_orch_id() -> str:
    return f"ORCH-{uuid4().hex[:12].upper()}"


class OrchestrationRun(Base):
    """Persisted multi-agent orchestration run state machine (Phase 7B-7)."""

    __tablename__ = "orchestration_runs"
    __table_args__ = (
        Index("ix_orch_runs_entity_created", "entity_id", "created_at"),
        Index("ix_orch_runs_state", "current_state"),
    )

    orchestration_run_id: Mapped[str] = mapped_column(
        String(128), primary_key=True, default=_new_orch_id
    )
    correlation_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    idempotency_key: Mapped[str | None] = mapped_column(String(128), nullable=True, unique=True)
    entity_id: Mapped[str] = mapped_column(String(128), nullable=False)
    mode: Mapped[str] = mapped_column(String(64), nullable=False)
    requested_by: Mapped[str] = mapped_column(String(128), nullable=False)
    requested_role: Mapped[str] = mapped_column(String(64), nullable=False)
    current_state: Mapped[str] = mapped_column(String(64), nullable=False, default="pending")
    stages_json: Mapped[dict[str, Any]] = mapped_column(FlexibleJSON, nullable=False, default=dict)
    trace_ids_json: Mapped[dict[str, str]] = mapped_column(FlexibleJSON, nullable=False, default=dict)
    error_stage: Mapped[str | None] = mapped_column(String(64), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    simulation_only: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    live_execution_permitted: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_synthetic: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False
    )

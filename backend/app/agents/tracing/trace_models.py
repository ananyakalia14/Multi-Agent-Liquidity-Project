from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from sqlalchemy import (
    JSON,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

FlexibleJSON = JSON().with_variant(JSONB(), "postgresql")


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _new_trace_id() -> str:
    return f"TRC-{uuid4().hex[:12].upper()}"


class AgentTrace(Base):
    """Top-level execution trace for a single BaseAgent invocation."""

    __tablename__ = "agent_traces"
    __table_args__ = (
        Index("ix_agent_traces_agent_created", "agent_id", "started_at"),
        Index("ix_agent_traces_run_id", "run_id"),
    )

    trace_id: Mapped[str] = mapped_column(String(128), primary_key=True, default=_new_trace_id)
    agent_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    run_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    entity_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    user_id: Mapped[str] = mapped_column(String(128), nullable=False)
    user_role: Mapped[str] = mapped_column(String(64), nullable=False)
    correlation_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="running", index=True)
    iterations: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    tool_calls_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    error_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    events: Mapped[list[AgentTraceEvent]] = relationship(
        back_populates="trace",
        cascade="all, delete-orphan",
        order_by="AgentTraceEvent.event_sequence",
    )


class AgentTraceEvent(Base):
    """Ordered lifecycle event emitted during a BaseAgent execution."""

    __tablename__ = "agent_trace_events"
    __table_args__ = (
        Index("ix_agent_trace_events_trace_seq", "trace_id", "event_sequence"),
    )

    event_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    trace_id: Mapped[str] = mapped_column(
        String(128), ForeignKey("agent_traces.trace_id", ondelete="CASCADE"), nullable=False, index=True
    )
    agent_id: Mapped[str] = mapped_column(String(128), nullable=False)
    event_sequence: Mapped[int] = mapped_column(Integer, nullable=False)
    event_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
    duration_ms: Mapped[float | None] = mapped_column(Float, nullable=True)
    tool_name: Mapped[str | None] = mapped_column(String(128), nullable=True)
    status: Mapped[str | None] = mapped_column(String(32), nullable=True)
    error_info: Mapped[str | None] = mapped_column(Text, nullable=True)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(FlexibleJSON, nullable=False, default=dict)

    trace: Mapped[AgentTrace] = relationship(back_populates="events")

from __future__ import annotations

import logging
import re
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.tracing.trace_models import AgentTrace, AgentTraceEvent

logger = logging.getLogger(__name__)

SENSITIVE_KEY_PATTERNS = re.compile(
    r"(api[_-]?key|secret|password|token|authorization|cookie|encryption[_-]?key|cf[_-]?access)",
    re.IGNORECASE,
)
SECRET_VALUE_PATTERNS = [
    re.compile(r"sk-[A-Za-z0-9_\-]{8,}"),
    re.compile(r"gsk_[A-Za-z0-9_\-]{8,}"),
    re.compile(r"Bearer\s+[A-Za-z0-9._\-]{10,}", re.IGNORECASE),
    re.compile(r"eyJ[A-Za-z0-9_\-]+\.[A-Za-z0-9_\-]+\.[A-Za-z0-9_\-]+"),
]


def redact_text(value: str | None) -> str | None:
    """Scrub API keys, bearer tokens, and JWTs before persisting trace messages."""
    if value is None:
        return None
    sanitised = value
    for pat in SECRET_VALUE_PATTERNS:
        sanitised = pat.sub("[REDACTED]", sanitised)
    return sanitised[:2000]


def redact_metadata(data: dict[str, Any] | None) -> dict[str, Any]:
    """Recursively redact sensitive keys and token patterns from trace metadata."""
    if not data:
        return {}
    out: dict[str, Any] = {}
    for k, v in data.items():
        if SENSITIVE_KEY_PATTERNS.search(str(k)):
            out[k] = "[REDACTED]"
        elif isinstance(v, dict):
            out[k] = redact_metadata(v)
        elif isinstance(v, str):
            out[k] = redact_text(v)
        elif isinstance(v, list):
            out[k] = [
                redact_metadata(item)
                if isinstance(item, dict)
                else (redact_text(item) if isinstance(item, str) else item)
                for item in v
            ]
        else:
            out[k] = v
    return out


class TraceService:
    """Persists sanitised agent traces and ordered lifecycle events.

    Persistence failures are logged and NEVER convert a failed agent execution
    into a successful one.
    """

    def __init__(self, db: Session | None = None) -> None:
        self._db = db
        self._in_memory_events: dict[str, list[dict[str, Any]]] = {}

    def start_trace(
        self,
        *,
        trace_id: str,
        agent_id: str,
        entity_id: str,
        user_id: str,
        user_role: str,
        run_id: str | None = None,
        correlation_id: str | None = None,
        started_at: datetime | None = None,
    ) -> None:
        ts = started_at or datetime.now(timezone.utc)
        self._in_memory_events[trace_id] = []
        if self._db is None:
            return
        try:
            self._db.add(
                AgentTrace(
                    trace_id=trace_id,
                    agent_id=agent_id,
                    run_id=run_id,
                    entity_id=entity_id,
                    user_id=user_id,
                    user_role=user_role,
                    correlation_id=correlation_id,
                    status="running",
                    started_at=ts,
                )
            )
            self._db.commit()
        except Exception as exc:
            logger.warning("TraceService.start_trace failed for %s: %s", trace_id, exc)
            try:
                self._db.rollback()
            except Exception:
                pass

    def record_event(
        self,
        *,
        trace_id: str,
        agent_id: str,
        event_sequence: int,
        event_type: str,
        duration_ms: float | None = None,
        tool_name: str | None = None,
        status: str | None = None,
        error_info: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        clean_err = redact_text(error_info)
        clean_meta = redact_metadata(metadata)
        ts = datetime.now(timezone.utc)
        event_dict = {
            "trace_id": trace_id,
            "agent_id": agent_id,
            "event_sequence": event_sequence,
            "event_type": event_type,
            "timestamp": ts.isoformat(),
            "duration_ms": round(duration_ms, 2) if duration_ms is not None else None,
            "tool_name": tool_name,
            "status": status,
            "error_info": clean_err,
            "metadata": clean_meta,
        }
        self._in_memory_events.setdefault(trace_id, []).append(event_dict)
        if self._db is not None:
            try:
                self._db.add(
                    AgentTraceEvent(
                        trace_id=trace_id,
                        agent_id=agent_id,
                        event_sequence=event_sequence,
                        event_type=event_type,
                        timestamp=ts,
                        duration_ms=event_dict["duration_ms"],
                        tool_name=tool_name,
                        status=status,
                        error_info=clean_err,
                        metadata_json=clean_meta,
                    )
                )
                self._db.commit()
            except Exception as exc:
                logger.warning("TraceService.record_event failed for %s: %s", trace_id, exc)
                try:
                    self._db.rollback()
                except Exception:
                    pass
        return event_dict

    def finish_trace(
        self,
        *,
        trace_id: str,
        status: str,
        iterations: int,
        tool_calls_count: int,
        completed_at: datetime | None = None,
        error_code: str | None = None,
        error_message: str | None = None,
    ) -> None:
        if self._db is None:
            return
        try:
            trace = self._db.get(AgentTrace, trace_id)
            if trace is None:
                return
            trace.status = status
            trace.iterations = iterations
            trace.tool_calls_count = tool_calls_count
            trace.error_code = error_code
            trace.error_message = redact_text(error_message)
            trace.completed_at = completed_at or datetime.now(timezone.utc)
            self._db.commit()
        except Exception as exc:
            logger.warning("TraceService.finish_trace failed for %s: %s", trace_id, exc)
            try:
                self._db.rollback()
            except Exception:
                pass

    def get_in_memory_events(self, trace_id: str) -> list[dict[str, Any]]:
        return list(self._in_memory_events.get(trace_id, []))

    @staticmethod
    def list_traces(db: Session, *, limit: int = 50, agent_id: str | None = None) -> list[AgentTrace]:
        stmt = select(AgentTrace)
        if agent_id:
            stmt = stmt.where(AgentTrace.agent_id == agent_id)
        return (
            db.execute(stmt.order_by(AgentTrace.started_at.desc()).limit(limit))
            .scalars()
            .all()
        )

    @staticmethod
    def get_trace_with_events(db: Session, trace_id: str) -> AgentTrace | None:
        return db.get(AgentTrace, trace_id)

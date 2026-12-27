from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class HealthResponse(BaseModel):
    status: str
    app_name: str
    version: str
    environment: str
    orchestration_mode: str
    live_banking_execution_enabled: bool
    database_status: str
    timestamp: datetime


class WorkflowRegistryStatus(BaseModel):
    workflow_key: str
    flow_id_configured: bool
    invoke_url_configured: bool
    ready: bool
    note: str | None = None


class AgentiQXHealthResponse(BaseModel):
    status: str
    base_url_configured: bool
    api_key_configured: bool
    auth_header: str
    auth_scheme: str
    health_check_performed: bool
    reachable: bool | None = None
    http_status_code: int | None = None
    message: str
    workflows: list[WorkflowRegistryStatus] = Field(default_factory=list)
    details: dict[str, Any] = Field(default_factory=dict)

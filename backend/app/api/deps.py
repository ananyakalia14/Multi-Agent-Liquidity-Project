from __future__ import annotations

from typing import Annotated

from fastapi import Depends

from app.core.config import Settings, get_settings
from app.integrations.agentiqx.client import AgentiQXClient
from app.services.orchestrator import WorkflowOrchestrator


def get_agentiqx_client(
    settings: Annotated[Settings, Depends(get_settings)],
) -> AgentiQXClient:
    return AgentiQXClient(settings=settings)


def get_orchestrator(
    settings: Annotated[Settings, Depends(get_settings)],
    client: Annotated[AgentiQXClient, Depends(get_agentiqx_client)],
) -> WorkflowOrchestrator:
    return WorkflowOrchestrator(settings=settings, agentiqx_client=client)

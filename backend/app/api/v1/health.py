from __future__ import annotations

from datetime import datetime, timezone
from typing import Annotated

from fastapi import APIRouter, Depends

from app.api.deps import get_agentiqx_client
from app.core.config import Settings, get_settings
from app.db.session import check_database_connection
from app.integrations.agentiqx.client import AgentiQXClient
from app.schemas.health import AgentiQXHealthResponse, HealthResponse

router = APIRouter(tags=["Health & Integration Monitoring"])


@router.get("/health", response_model=HealthResponse)
def health_check(settings: Annotated[Settings, Depends(get_settings)]) -> HealthResponse:
    db_ok, db_status = check_database_connection()
    return HealthResponse(
        status="ok" if db_ok else "degraded",
        app_name=settings.app_name,
        version=settings.app_version,
        environment=settings.app_env,
        orchestration_mode=settings.orchestration_mode,
        live_banking_execution_enabled=settings.enable_live_banking_execution,
        database_status=db_status,
        timestamp=datetime.now(timezone.utc),
    )


@router.get("/integrations/agentiqx/health", response_model=AgentiQXHealthResponse)
async def agentiqx_health_check(
    client: Annotated[AgentiQXClient, Depends(get_agentiqx_client)],
) -> AgentiQXHealthResponse:
    result = await client.validate_agentiqx_connection()
    return AgentiQXHealthResponse.model_validate(result)

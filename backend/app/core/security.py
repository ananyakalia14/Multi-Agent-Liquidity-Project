from __future__ import annotations

import hmac
import hashlib
from typing import Annotated

from fastapi import Depends, Header, HTTPException, status

from app.core.config import Settings, get_settings


def verify_service_api_key(
    settings: Annotated[Settings, Depends(get_settings)],
    x_service_api_key: Annotated[str | None, Header(alias="X-Service-API-Key")] = None,
    authorization: Annotated[str | None, Header(alias="Authorization")] = None,
) -> str:
    """Authenticate service-to-service calls from AgentiQX HTTP API Tool components."""
    expected = settings.service_api_key
    if not expected:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="SERVICE_API_KEY is not configured on the backend.",
        )

    presented: str | None = x_service_api_key
    if not presented and authorization and authorization.lower().startswith("bearer "):
        presented = authorization[7:].strip()

    if not presented or not hmac.compare_digest(presented, expected):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing service API key.",
        )
    return "agentiqx_service"


def verify_webhook_signature(
    raw_body: bytes,
    signature_header: str | None,
    secret: str,
) -> bool:
    """Verify HMAC-SHA256 webhook signature when WEBHOOK_SIGNING_SECRET is configured."""
    if not secret:
        return True
    if not signature_header:
        return False
    digest = hmac.new(secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
    expected_prefixed = f"sha256={digest}"
    return hmac.compare_digest(signature_header, digest) or hmac.compare_digest(
        signature_header, expected_prefixed
    )

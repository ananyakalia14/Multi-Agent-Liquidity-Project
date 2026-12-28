"""Hosted authentication: verified Supabase identity + private MoneyFlow role."""
from __future__ import annotations

import httpx
from fastapi import HTTPException
from sqlalchemy import text
from starlette.concurrency import run_in_threadpool
from uuid import UUID

from app.core.config import Settings
from app.core.jwt_auth import AuthenticatedUser, VALID_ROLES
from app.db.session import SessionLocal


def _role_for_user(user_id: str) -> str | None:
    with SessionLocal() as db:
        return db.execute(
            text("SELECT role FROM liquidityos.app_memberships WHERE user_id = CAST(:uid AS uuid)"),
            {"uid": user_id},
        ).scalar_one_or_none()


async def _identity(user: dict) -> AuthenticatedUser:
    try:
        uid = str(UUID(str(user["id"])))
    except (KeyError, ValueError, TypeError) as exc:
        raise HTTPException(401, "Invalid Supabase identity.") from exc
    role = await run_in_threadpool(_role_for_user, uid)
    if role not in VALID_ROLES:
        raise HTTPException(403, "Your account has not been authorized for MoneyFlow.")
    return AuthenticatedUser(username=uid, role=role)


def _auth_headers(settings: Settings) -> dict[str, str]:
    return {"apikey": settings.supabase_publishable_key}


async def verify_cloud_token(token: str, settings: Settings) -> AuthenticatedUser:
    try:
        async with httpx.AsyncClient(timeout=10, follow_redirects=False) as client:
            response = await client.get(
                f"{settings.supabase_url.rstrip('/')}/auth/v1/user",
                headers={**_auth_headers(settings), "Authorization": f"Bearer {token}"},
            )
    except httpx.HTTPError as exc:
        raise HTTPException(503, "Authentication service unavailable.") from exc
    if response.status_code != 200:
        raise HTTPException(401, "Invalid or expired session.")
    return await _identity(response.json())


async def login_cloud(email: str, password: str | None, settings: Settings) -> dict[str, str]:
    if not password or "@" not in email:
        raise HTTPException(401, "Enter your Supabase email and password.")
    try:
        async with httpx.AsyncClient(timeout=10, follow_redirects=False) as client:
            response = await client.post(
                f"{settings.supabase_url.rstrip('/')}/auth/v1/token",
                params={"grant_type": "password"},
                headers=_auth_headers(settings),
                json={"email": email, "password": password},
            )
    except httpx.HTTPError as exc:
        raise HTTPException(503, "Authentication service unavailable.") from exc
    if response.status_code != 200:
        raise HTTPException(401, "Invalid credentials or unverified email.")
    data = response.json()
    user = await _identity(data.get("user") or {})
    return {
        "access_token": data["access_token"],
        "token_type": "bearer",
        "username": data["user"].get("email") or user.username,
        "role": user.role,
    }

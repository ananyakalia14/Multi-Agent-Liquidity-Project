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


def _provision_demo_role(user_id: str, role: str) -> str | None:
    # The DB function checks confirmed Auth identity + signup metadata and never overwrites memberships.
    with SessionLocal() as db:
        result = db.execute(text("SELECT liquidityos.provision_demo_member(CAST(:uid AS uuid), :role)"),
                            {"uid": user_id, "role": role}).scalar_one_or_none()
        db.commit()
        return result


async def _identity(user: dict, *, allow_enrollment: bool = False) -> AuthenticatedUser:
    try:
        uid = str(UUID(str(user["id"])))
    except (KeyError, ValueError, TypeError) as exc:
        raise HTTPException(401, "Invalid Supabase identity.") from exc
    role = await run_in_threadpool(_role_for_user, uid)
    if role is None and allow_enrollment and user.get("email_confirmed_at"):
        metadata = user.get("user_metadata") or {}
        requested = metadata.get("moneyflow_demo_role")
        if requested in ("treasury_analyst", "treasury_approver", "auditor"):
            role = await run_in_threadpool(_provision_demo_role, uid, requested)
    if role not in VALID_ROLES:
        raise HTTPException(403, "Your account has not been authorized for MoneyFlow. Sign up for demo access first.")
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
    user = await _identity(data.get("user") or {}, allow_enrollment=True)
    return {
        "access_token": data["access_token"],
        "token_type": "bearer",
        "username": data["user"].get("email") or user.username,
        "role": user.role,
    }


async def signup_cloud(email: str, password: str, role: str, settings: Settings) -> dict[str, str]:
    if role not in ("treasury_analyst", "treasury_approver", "auditor"):
        raise HTTPException(400, "Select an allowed demo role.")
    if "@" not in email or len(password) < 8:
        raise HTTPException(400, "Enter a valid email and password of at least eight characters.")
    try:
        async with httpx.AsyncClient(timeout=15, follow_redirects=False) as client:
            response = await client.post(
                f"{settings.supabase_url.rstrip('/')}/auth/v1/signup",
                headers=_auth_headers(settings),
                json={"email": email.strip().lower(), "password": password,
                      "data": {"moneyflow_demo_role": role}},
            )
    except httpx.HTTPError:
        raise HTTPException(503, "Authentication service unavailable.") from None
    if response.status_code == 429:
        raise HTTPException(429, "Too many signup attempts. Try again later.")
    if response.status_code >= 400:
        raise HTTPException(400, "Signup could not be completed. Check the email and password, or sign in if already registered.")
    # Never provision from an unverified signup response. First verified login grants membership.
    return {"status": "confirmation_required", "message": "Check your email to confirm the account, then return to MoneyFlow and sign in."}

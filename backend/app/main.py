from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from app.api.v1.router import api_router
from app.core.config import get_settings
from app.db.session import check_database_connection


def create_app() -> FastAPI:
    settings = get_settings()
    production = settings.app_env.lower() == "production"

    if settings.enable_live_banking_execution:
        raise RuntimeError("Safety guard: live banking execution must remain disabled.")
    if production:
        if settings.database_schema != "liquidityos":
            raise RuntimeError("Production requires the isolated liquidityos database schema.")
        if not all([settings.supabase_url.startswith("https://"), settings.supabase_publishable_key,
                    settings.service_api_key, settings.webhook_signing_secret]):
            raise RuntimeError("Production authentication and integration secrets are required.")

    app = FastAPI(
        title=f"{settings.app_name} API",
        version=settings.app_version,
        description="Banking Treasury Intelligence & Liquidity Management (simulation only).",
        openapi_url=None if production else f"{settings.api_v1_prefix}/openapi.json",
        docs_url=None if production else "/docs",
        redoc_url=None if production else "/redoc",
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    if production:
        from app.core.cloud_auth import verify_cloud_token

        @app.middleware("http")
        async def authenticate_api(request: Request, call_next):
            path = request.url.path
            prefix = settings.api_v1_prefix
            if path.startswith(prefix + "/"):
                relative = path[len(prefix):]
                # These service endpoints perform their own key/signature verification.
                public_paths = {"/health", "/ready", "/auth/token", "/auth/signup"}
                service_path = relative.startswith(("/agent-tools/", "/webhooks/agentiqx/"))
                if relative not in public_paths and not service_path and request.method != "OPTIONS":
                    auth = request.headers.get("Authorization", "")
                    if not auth.lower().startswith("bearer "):
                        return JSONResponse({"detail": "Authentication required."}, status_code=401)
                    try:
                        user = await verify_cloud_token(auth[7:].strip(), settings)
                    except HTTPException as exc:
                        return JSONResponse({"detail": exc.detail}, status_code=exc.status_code)
                    request.state.cloud_user = user
                    if user.role == "auditor" and request.method not in {"GET", "HEAD", "OPTIONS"}:
                        return JSONResponse({"detail": "Auditors are read-only."}, status_code=403)
            return await call_next(request)

    @app.get(settings.api_v1_prefix + "/ready")
    def readiness():
        ok, _ = check_database_connection()
        return JSONResponse({"status": "ready" if ok else "unavailable"}, status_code=200 if ok else 503)

    app.include_router(api_router, prefix=settings.api_v1_prefix)
    if settings.frontend_dir:
        frontend = Path(settings.frontend_dir)
        if not frontend.is_dir():
            raise RuntimeError("Configured frontend export is missing.")
        app.mount("/", StaticFiles(directory=frontend, html=True), name="frontend")
    return app


app = create_app()

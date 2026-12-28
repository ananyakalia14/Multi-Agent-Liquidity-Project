from fastapi import HTTPException
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.core.jwt_auth import AuthenticatedUser


def test_cloud_boundary(monkeypatch):
    from app import main
    from app.core import cloud_auth

    settings = Settings(app_env="production", database_schema="liquidityos",
                        supabase_url="https://example.supabase.co",
                        supabase_publishable_key="test-publishable",
                        service_api_key="test-service", webhook_signing_secret="test-webhook")
    monkeypatch.setattr(main, "get_settings", lambda: settings)
    monkeypatch.setattr(main, "check_database_connection", lambda: (True, "connected"))

    async def verify(token, _settings):
        if token != "auditor":
            raise HTTPException(401, "Invalid token")
        return AuthenticatedUser(username="authenticated-auditor", role="auditor")

    monkeypatch.setattr(cloud_auth, "verify_cloud_token", verify)
    with TestClient(main.create_app()) as client:
        assert client.get("/api/v1/ready").status_code == 200
        assert client.get("/api/v1/entities").status_code == 401
        assert client.get("/api/v1/entities", headers={"Authorization": "Bearer fake"}).status_code == 401
        assert client.post("/api/v1/funding/optimise", headers={"Authorization": "Bearer auditor"}, json={}).status_code == 403
        assert client.get("/docs").status_code == 404


def test_missing_cloud_membership(monkeypatch):
    import asyncio
    import pytest
    from app.core import cloud_auth

    monkeypatch.setattr(cloud_auth, "_role_for_user", lambda _user_id: None)
    with pytest.raises(HTTPException) as exc:
        asyncio.run(cloud_auth._identity({"id": "00000000-0000-4000-8000-000000000001",
                                          "user_metadata": {"role": "admin"}}))
    assert exc.value.status_code == 403

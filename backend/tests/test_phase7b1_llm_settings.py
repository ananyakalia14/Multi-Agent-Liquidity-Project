from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.agents.llm.ollama_provider import (
    LLMConfigUpdate,
    OllamaProvider,
    SSRFValidationError,
    calculate_shortfall_tool_fn,
    validate_ollama_url,
)
from app.core.config import Settings, get_settings


def test_ssrf_allowlist_blocks_metadata_and_arbitrary_hosts() -> None:
    allowed = "localhost,127.0.0.1,.trycloudflare.com"
    assert validate_ollama_url("http://localhost:11434", allowed) == "http://localhost:11434"
    assert (
        validate_ollama_url("https://demo-tunnel.trycloudflare.com/", allowed)
        == "https://demo-tunnel.trycloudflare.com"
    )
    with pytest.raises(SSRFValidationError):
        validate_ollama_url("http://169.254.169.254/latest/meta-data", allowed)
    with pytest.raises(SSRFValidationError):
        validate_ollama_url("https://evil.example.com", allowed)
    with pytest.raises(SSRFValidationError):
        validate_ollama_url("file:///etc/passwd", allowed)


def test_provider_encrypts_secret_at_rest_and_masks_public_output(tmp_path: Path) -> None:
    cfg_file = tmp_path / "llm_settings.json"
    settings = Settings(
        llm_settings_encryption_key="unit-test-encryption-key",
        llm_settings_path=str(cfg_file),
        llm_allowed_hosts="localhost,127.0.0.1,.trycloudflare.com",
    )
    provider = OllamaProvider(settings)
    saved = provider.save_config(
        LLMConfigUpdate(
            base_url="https://abc-123.trycloudflare.com",
            model_name="llama3.2",
            cf_access_client_id="client-id-123",
            cf_access_client_secret="super-secret-token",
        )
    )
    raw_disk = cfg_file.read_text(encoding="utf-8")
    assert "super-secret-token" not in raw_disk
    assert saved.cf_access_client_secret_enc != ""

    pub = provider.public_config(saved)
    assert "cf_access_client_secret" not in pub
    assert pub["cf_access_client_secret_configured"] is True


def test_shortfall_calculator_tool_math() -> None:
    res = calculate_shortfall_tool_fn("70000000", "80000000")
    assert res["shortfall"] == "10000000.00"
    assert res["buffer_satisfied"] is False

    ok = calculate_shortfall_tool_fn("90000000", "80000000")
    assert ok["shortfall"] == "0.00"
    assert ok["buffer_satisfied"] is True


def test_llm_settings_endpoints_enforce_admin_rbac(
    client: TestClient,
    test_settings: Settings,
    tmp_path: Path,
) -> None:
    test_settings.jwt_secret_key = "test-phase7b1-jwt-secret"
    test_settings.llm_settings_path = str(tmp_path / "api_llm.json")
    client.app.dependency_overrides[get_settings] = lambda: test_settings

    # Unauthenticated blocked
    assert client.get("/api/v1/settings/llm").status_code == 401

    analyst_tok = client.post(
        "/api/v1/auth/token", json={"username": "alice", "role": "treasury_analyst"}
    ).json()["access_token"]
    admin_tok = client.post(
        "/api/v1/auth/token", json={"username": "root_admin", "role": "admin"}
    ).json()["access_token"]

    # Non-admin blocked
    assert (
        client.get(
            "/api/v1/settings/llm", headers={"Authorization": f"Bearer {analyst_tok}"}
        ).status_code
        == 403
    )

    # Admin allowed; SSRF rejected with 400
    admin_hdr = {"Authorization": f"Bearer {admin_tok}"}
    assert client.get("/api/v1/settings/llm", headers=admin_hdr).status_code == 200
    bad = client.put(
        "/api/v1/settings/llm",
        headers=admin_hdr,
        json={"base_url": "http://169.254.169.254", "model_name": "llama3.2"},
    )
    assert bad.status_code == 400

    good = client.put(
        "/api/v1/settings/llm",
        headers=admin_hdr,
        json={"base_url": "http://localhost:11434", "model_name": "llama3.2"},
    )
    assert good.status_code == 200
    assert good.json()["model_name"] == "llama3.2"


def test_cloud_tunnel_draft_and_encrypted_proxy_token(tmp_path: Path) -> None:
    settings = Settings(app_env="production", llm_settings_path=str(tmp_path / "cloud.json"),
                        llm_settings_encryption_key="unit-test-key", llm_allowed_hosts=".trycloudflare.com")
    provider = OllamaProvider(settings)
    base = "https://moneyflow-test.trycloudflare.com"
    with pytest.raises(SSRFValidationError):
        provider.draft_config(LLMConfigUpdate(base_url=base, model_name="qwen3:4b"))
    draft = provider.draft_config(LLMConfigUpdate(base_url=base, model_name="qwen3:4b",
                                                 tunnel_token="not-a-real-secret-for-testing"))
    assert provider._headers(draft)["Authorization"] == "Bearer not-a-real-secret-for-testing"
    assert not (tmp_path / "cloud.json").exists()
    saved = provider.save_config(LLMConfigUpdate(base_url=base, model_name="qwen3:4b",
                                                   tunnel_token="not-a-real-secret-for-testing"))
    assert "not-a-real-secret-for-testing" not in (tmp_path / "cloud.json").read_text()
    assert provider.public_config(saved)["tunnel_token_configured"]
    assert provider.draft_config(LLMConfigUpdate(base_url=base, model_name="llama3.2:3b")).tunnel_token_enc
    with pytest.raises(SSRFValidationError):
        provider.draft_config(LLMConfigUpdate(base_url="https://new.trycloudflare.com", model_name="qwen3:4b"))
    with pytest.raises(SSRFValidationError):
        provider.draft_config(LLMConfigUpdate(base_url="http://moneyflow-test.trycloudflare.com", model_name="qwen3:4b",
                                              tunnel_token="not-a-real-secret-for-testing"))

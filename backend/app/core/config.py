from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables / local .env."""

    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # --- Application ---
    app_name: str = "MoneyFlow"
    app_env: str = "development"
    app_version: str = "0.1.0"
    debug: bool = False
    log_level: str = "INFO"
    api_v1_prefix: str = "/api/v1"
    orchestration_mode: Literal["backend", "integration_foundation"] = "backend"

    # --- Security / Service Auth ---
    service_api_key: str = ""
    webhook_signing_secret: str = ""
    jwt_secret_key: str = ""
    jwt_algorithm: str = "HS256"
    jwt_access_token_expire_minutes: int = 60

    # --- Database ---
    database_url: str = "postgresql+psycopg://liquidityos:liquidityos_dev@localhost:5432/liquidityos"
    redis_url: str = ""
    database_schema: str = ""
    supabase_url: str = ""
    supabase_publishable_key: str = ""
    frontend_dir: str = ""

    # --- AgentiQX Global Settings ---
    agentiqx_base_url: str = ""
    agentiqx_api_key: str = ""
    agentiqx_auth_header: str = "Authorization"
    agentiqx_auth_scheme: str = "Bearer"
    agentiqx_request_format: Literal["envelope", "langflow_run"] = "envelope"
    agentiqx_output_type: str = "chat"
    agentiqx_timeout_seconds: float = Field(default=120.0, gt=0)
    agentiqx_max_retries: int = Field(default=2, ge=0, le=5)
    agentiqx_retry_backoff_seconds: float = Field(default=1.0, ge=0)
    agentiqx_verify_ssl: bool = True
    agentiqx_health_url: str = ""
    agentiqx_execution_status_url_template: str = ""
    agentiqx_callback_base_url: str = ""

    # --- AgentiQX Per-Workflow Registry ---
    agentiqx_integration_flow_id: str = ""
    agentiqx_integration_invoke_url: str = ""

    agentiqx_wf1_flow_id: str = ""
    agentiqx_wf1_invoke_url: str = ""

    agentiqx_wf2_flow_id: str = ""
    agentiqx_wf2_invoke_url: str = ""

    agentiqx_wf3_flow_id: str = ""
    agentiqx_wf3_invoke_url: str = ""

    agentiqx_wf4_flow_id: str = ""
    agentiqx_wf4_invoke_url: str = ""

    agentiqx_ollama_reference_flow_id: str = ""
    agentiqx_ollama_reference_invoke_url: str = ""

    # --- Ollama ---
    ollama_base_url: str = "http://localhost:11434"
    ollama_default_model: str = ""
    ollama_timeout_seconds: float = Field(default=120.0, gt=0)
    llm_settings_encryption_key: str = ""
    llm_allowed_hosts: str = "localhost,127.0.0.1,.trycloudflare.com"
    llm_settings_path: str = ".runtime_llm_settings.json"

    # --- Hosted inference ---
    groq_api_key: str = ""
    groq_model: str = "llama-3.3-70b-versatile"
    groq_timeout_seconds: float = Field(default=90.0, gt=0, le=120)
    # --- Safety Guardrail ---
    enable_live_banking_execution: bool = False


@lru_cache
def get_settings() -> Settings:
    return Settings()

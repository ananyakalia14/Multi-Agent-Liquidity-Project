from __future__ import annotations

import base64
import hashlib
import json
from decimal import Decimal
from pathlib import Path
from typing import Any, Literal
from urllib.parse import urljoin, urlparse

import httpx
from cryptography.fernet import Fernet, InvalidToken
from pydantic import BaseModel, Field

from app.core.config import Settings


class LLMConfig(BaseModel):
    provider: Literal["ollama"] = "ollama"
    base_url: str = "http://localhost:11434"
    model_name: str = ""
    temperature: float = Field(default=0.1, ge=0.0, le=2.0)
    num_ctx: int = Field(default=8192, ge=512, le=131072)
    num_predict: int = Field(default=512, ge=16, le=8192)
    timeout_seconds: float = Field(default=60.0, gt=0.0, le=300.0)
    tool_calling_enabled: bool = True
    cf_access_client_id: str = ""
    # Encrypted at rest; never returned raw by GET endpoints
    cf_access_client_secret_enc: str = ""
    tunnel_token_enc: str = ""


class LLMConfigUpdate(BaseModel):
    provider: Literal["ollama"] = "ollama"
    base_url: str = Field(..., min_length=1)
    model_name: str = ""
    temperature: float = Field(default=0.1, ge=0.0, le=2.0)
    num_ctx: int = Field(default=8192, ge=512, le=131072)
    num_predict: int = Field(default=512, ge=16, le=8192)
    timeout_seconds: float = Field(default=60.0, gt=0.0, le=300.0)
    tool_calling_enabled: bool = True
    cf_access_client_id: str | None = None
    cf_access_client_secret: str | None = None
    tunnel_token: str | None = Field(default=None, max_length=1024)


class SSRFValidationError(ValueError):
    """Raised when an LLM endpoint URL violates the host allow-list."""


def _derive_fernet(settings: Settings) -> Fernet:
    raw_key = settings.llm_settings_encryption_key.strip()
    if raw_key:
        try:
            return Fernet(raw_key.encode("utf-8"))
        except Exception:
            digest = hashlib.sha256(raw_key.encode("utf-8")).digest()
            return Fernet(base64.urlsafe_b64encode(digest))
    # Fallback derived from JWT secret (dev convenience; set LLM_SETTINGS_ENCRYPTION_KEY in prod)
    seed = settings.jwt_secret_key or settings.service_api_key or "liquidityos-local-dev-key"
    digest = hashlib.sha256(seed.encode("utf-8")).digest()
    return Fernet(base64.urlsafe_b64encode(digest))


def validate_ollama_url(url: str, allowed_hosts_csv: str) -> str:
    """Validate URL scheme and host allow-list to prevent SSRF attacks."""
    cleaned = url.strip().rstrip("/")
    parsed = urlparse(cleaned)
    if parsed.scheme not in ("http", "https"):
        raise SSRFValidationError("Ollama Base URL must use http:// or https://.")
    host = (parsed.hostname or "").lower()
    if not host:
        raise SSRFValidationError("Ollama Base URL must include a valid hostname.")
    if parsed.username or parsed.password or parsed.query or parsed.fragment or parsed.path not in ('', '/'):
        raise SSRFValidationError('Use a base URL without credentials, path, query, or fragment.')

    # Explicitly block cloud metadata / link-local ranges
    if host in ("169.254.169.254", "metadata.google.internal") or host.startswith("169.254."):
        raise SSRFValidationError(f"Host '{host}' is blocked by SSRF policy.")

    allowed = [h.strip().lower() for h in allowed_hosts_csv.split(",") if h.strip()]
    if not allowed:
        raise SSRFValidationError('No Ollama hosts are allowed.')

    for entry in allowed:
        if entry.startswith("."):
            if host.endswith(entry) and len(host) > len(entry):
                return cleaned
        elif host == entry:
            return cleaned

    raise SSRFValidationError(
        f"Host '{host}' is not in LLM_ALLOWED_HOSTS ({', '.join(allowed)})."
    )


def calculate_shortfall_tool_fn(projected_balance: str, minimum_buffer: str) -> dict[str, str | bool]:
    """Harmless deterministic Decimal shortfall calculator used for tool-calling verification."""
    two_dp = Decimal("0.01")
    closing = Decimal(str(projected_balance)).quantize(two_dp)
    minimum = Decimal(str(minimum_buffer)).quantize(two_dp)
    shortfall = max(Decimal("0.00"), minimum - closing).quantize(two_dp)
    return {
        "projected_balance": str(closing),
        "minimum_buffer": str(minimum),
        "shortfall": str(shortfall),
        "buffer_satisfied": closing >= minimum,
    }


class OllamaProvider:
    """Central shared Ollama provider backed by langchain_ollama.ChatOllama."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._fernet = _derive_fernet(settings)
        self._config_path = Path(settings.llm_settings_path)

    def _decrypt_secret(self, token: str) -> str:
        if not token:
            return ""
        try:
            return self._fernet.decrypt(token.encode("utf-8")).decode("utf-8")
        except InvalidToken:
            return ""

    def _encrypt_secret(self, plaintext: str) -> str:
        if not plaintext:
            return ""
        return self._fernet.encrypt(plaintext.encode("utf-8")).decode("utf-8")

    def load_config(self) -> LLMConfig:
        if self._settings.database_schema == "liquidityos":
            from sqlalchemy import text
            from app.db.session import SessionLocal
            with SessionLocal() as db:
                raw = db.execute(text(
                    "SELECT config FROM liquidityos.llm_runtime_settings WHERE id = 1"
                )).scalar_one_or_none()
            if raw is not None:
                return LLMConfig.model_validate(raw)
        elif self._config_path.exists():
            raw = json.loads(self._config_path.read_text(encoding="utf-8"))
            return LLMConfig.model_validate(raw)
        return LLMConfig(
            base_url=self._settings.ollama_base_url,
            model_name=self._settings.ollama_default_model,
            timeout_seconds=self._settings.ollama_timeout_seconds,
        )

    def _validate_endpoint(self, url: str) -> str:
        validated = validate_ollama_url(url, self._settings.llm_allowed_hosts)
        if self._settings.app_env.lower() == "production":
            parsed = urlparse(validated)
            if parsed.scheme != "https" or parsed.port not in (None, 443):
                raise SSRFValidationError("Hosted Ollama requires an HTTPS Cloudflare endpoint on port 443.")
        return validated

    def draft_config(self, update: LLMConfigUpdate) -> LLMConfig:
        validated_url = self._validate_endpoint(update.base_url)
        current = self.load_config()
        same_origin = validated_url == current.base_url.rstrip("/")
        client_id = current.cf_access_client_id if same_origin and update.cf_access_client_id is None else (update.cf_access_client_id or "").strip()
        enc_secret = current.cf_access_client_secret_enc if same_origin and client_id == current.cf_access_client_id else ""
        enc_token = current.tunnel_token_enc if same_origin else ""
        if update.cf_access_client_secret is not None:
            enc_secret = self._encrypt_secret(update.cf_access_client_secret.strip())
        if update.tunnel_token is not None:
            enc_token = self._encrypt_secret(update.tunnel_token.strip())

        if self._settings.app_env.lower() == "production":
            host = urlparse(validated_url).hostname or ""
            if host.endswith(".trycloudflare.com") and not enc_token:
                raise SSRFValidationError("Quick Tunnels require the authenticated local proxy token.")
            if not enc_token and not (client_id and enc_secret):
                raise SSRFValidationError("Configure a proxy token or Cloudflare Access service credentials.")

        cfg = LLMConfig(
            provider=update.provider,
            base_url=validated_url,
            model_name=update.model_name.strip(),
            temperature=update.temperature,
            num_ctx=update.num_ctx,
            num_predict=update.num_predict,
            timeout_seconds=update.timeout_seconds,
            tool_calling_enabled=update.tool_calling_enabled,
            cf_access_client_id=client_id,
            cf_access_client_secret_enc=enc_secret,
            tunnel_token_enc=enc_token,
        )
        return cfg

    def save_config(self, update: LLMConfigUpdate) -> LLMConfig:
        cfg = self.draft_config(update)
        if self._settings.app_env.lower() == "production" and not cfg.model_name:
            raise SSRFValidationError("Select an installed model before activating the connection.")
        if self._settings.database_schema == "liquidityos":
            from sqlalchemy import text
            from app.db.session import SessionLocal
            with SessionLocal() as db:
                db.execute(text("""
                    INSERT INTO liquidityos.llm_runtime_settings (id, config, updated_at)
                    VALUES (1, CAST(:cfg AS json), now())
                    ON CONFLICT (id) DO UPDATE SET config = EXCLUDED.config, updated_at = now()
                """), {"cfg": cfg.model_dump_json()})
                db.commit()
        else:
            self._config_path.write_text(cfg.model_dump_json(indent=2), encoding="utf-8")
        return cfg

    def public_config(self, cfg: LLMConfig | None = None) -> dict[str, Any]:
        c = cfg or self.load_config()
        return {
            "provider": c.provider,
            "base_url": c.base_url,
            "model_name": c.model_name,
            "temperature": c.temperature,
            "num_ctx": c.num_ctx,
            "num_predict": c.num_predict,
            "timeout_seconds": c.timeout_seconds,
            "tool_calling_enabled": c.tool_calling_enabled,
            "cf_access_client_id_configured": bool(c.cf_access_client_id),
            "cf_access_client_secret_configured": bool(c.cf_access_client_secret_enc),
            "tunnel_token_configured": bool(c.tunnel_token_enc),
            "persisted_in_database": self._settings.database_schema == "liquidityos",
        }

    def _headers(self, cfg: LLMConfig) -> dict[str, str]:
        headers: dict[str, str] = {"Accept": "application/json"}
        secret = self._decrypt_secret(cfg.cf_access_client_secret_enc)
        if cfg.cf_access_client_id and secret:
            headers["CF-Access-Client-Id"] = cfg.cf_access_client_id
            headers["CF-Access-Client-Secret"] = secret
        token = self._decrypt_secret(cfg.tunnel_token_enc)
        if token:
            headers["Authorization"] = f"Bearer {token}"
        return headers

    async def list_models(self, cfg: LLMConfig | None = None) -> list[str]:
        cfg = cfg or self.load_config()
        base_url = self._validate_endpoint(cfg.base_url)
        tags_url = urljoin(base_url.rstrip("/") + "/", "api/tags")
        async with httpx.AsyncClient(timeout=cfg.timeout_seconds, follow_redirects=False) as client:
            resp = await client.get(tags_url, headers=self._headers(cfg))
            resp.raise_for_status()
            payload = resp.json()
        models = payload.get("models") or []
        return [
            str(m.get("name") or m.get("model"))
            for m in models
            if isinstance(m, dict) and (m.get("name") or m.get("model"))
        ]

    async def test_connection(self) -> dict[str, Any]:
        cfg = self.load_config()
        try:
            models = await self.list_models()
            return {
                "reachable": True,
                "status": "connected",
                "model_count": len(models),
                "models": models,
                "configured_model_available": (
                    cfg.model_name in models if cfg.model_name else None
                ),
            }
        except SSRFValidationError as exc:
            return {"reachable": False, "status": "ssrf_blocked", "error": str(exc)}
        except httpx.TimeoutException as exc:
            return {"reachable": False, "status": "timeout", "error": str(exc)}
        except (httpx.HTTPError, ValueError):
            return {"reachable": False, "status": "unreachable", "error": "Check the tunnel URL and authentication."}

    def get_chat_model(self, *, format_json: bool = False):
        from langchain_ollama import ChatOllama

        cfg = self.load_config()
        base_url = self._validate_endpoint(cfg.base_url)
        if not cfg.model_name:
            raise ValueError("Ollama model_name is not configured.")
        kwargs: dict[str, Any] = {
            "base_url": base_url,
            "model": cfg.model_name,
            "temperature": cfg.temperature,
            "num_ctx": cfg.num_ctx,
            "num_predict": cfg.num_predict,
        }
        headers = self._headers(cfg)
        if len(headers) > 1:
            kwargs["client_kwargs"] = {"headers": headers, "timeout": cfg.timeout_seconds, "follow_redirects": False}
        else:
            kwargs["client_kwargs"] = {"timeout": cfg.timeout_seconds, "follow_redirects": False}
        if format_json:
            kwargs["format"] = "json"
        return ChatOllama(**kwargs)

    async def test_prompt(self, prompt: str, *, expect_json: bool = False) -> dict[str, Any]:
        model = self.get_chat_model(format_json=expect_json)
        response = await model.ainvoke(prompt)
        content = response.content if isinstance(response.content, str) else str(response.content)
        result: dict[str, Any] = {
            "status": "completed",
            "model": self.load_config().model_name,
            "response_text": content,
            "json_valid": None,
            "parsed_json": None,
        }
        if expect_json:
            try:
                parsed = json.loads(content)
                result["json_valid"] = isinstance(parsed, dict)
                result["parsed_json"] = parsed
            except ValueError:
                result["json_valid"] = False
        return result

    async def test_tool_calling(
        self,
        projected_balance: str = "70000000",
        minimum_buffer: str = "80000000",
    ) -> dict[str, Any]:
        from langchain_core.messages import HumanMessage, ToolMessage
        from langchain_core.tools import tool

        @tool
        def shortfall_calculator(projected_balance: str, minimum_buffer: str) -> str:
            """Calculate deterministic liquidity shortfall (max(0, minimum_buffer - projected_balance))."""
            return json.dumps(calculate_shortfall_tool_fn(projected_balance, minimum_buffer))

        cfg = self.load_config()
        if not cfg.tool_calling_enabled:
            raise ValueError("Tool calling is disabled in LLM settings.")

        llm = self.get_chat_model().bind_tools([shortfall_calculator])
        prompt = (
            f"Our projected closing balance is {projected_balance} USD and minimum liquidity "
            f"buffer is {minimum_buffer} USD. Use the shortfall_calculator tool to calculate "
            "the shortfall and explain the result."
        )
        messages: list[Any] = [HumanMessage(content=prompt)]
        first_ai = await llm.ainvoke(messages)
        tool_calls = getattr(first_ai, "tool_calls", None) or []

        if not tool_calls:
            return {
                "status": "no_tool_called",
                "tool_called": False,
                "tool_calls": [],
                "tool_results": [],
                "final_response": str(first_ai.content),
            }

        messages.append(first_ai)
        tool_results: list[dict[str, Any]] = []
        for tc in tool_calls:
            args = tc.get("args") or {}
            out = calculate_shortfall_tool_fn(
                str(args.get("projected_balance", projected_balance)),
                str(args.get("minimum_buffer", minimum_buffer)),
            )
            tool_results.append({"name": tc.get("name"), "args": args, "output": out})
            messages.append(
                ToolMessage(content=json.dumps(out), tool_call_id=tc.get("id", "call_1"))
            )

        final_ai = await llm.ainvoke(messages)
        return {
            "status": "completed",
            "tool_called": True,
            "tool_calls": tool_calls,
            "tool_results": tool_results,
            "final_response": str(final_ai.content),
        }

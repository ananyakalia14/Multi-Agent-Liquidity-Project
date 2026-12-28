from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field

from app.agents.llm.ollama_provider import (
    LLMConfigUpdate,
    OllamaProvider,
    SSRFValidationError,
)
from app.core.config import Settings, get_settings
from app.core.jwt_auth import AuthenticatedUser, require_roles

router = APIRouter(prefix="/settings/llm", tags=["LLM Settings (Admin)"])


def get_ollama_provider(settings: Annotated[Settings, Depends(get_settings)]) -> OllamaProvider:
    return OllamaProvider(settings)


class TestPromptRequest(BaseModel):
    prompt: str = Field(..., min_length=1, max_length=2000)
    expect_json: bool = False


class TestToolRequest(BaseModel):
    projected_balance: str = "70000000"
    minimum_buffer: str = "80000000"


@router.get("/health")
async def llm_health(
    provider: Annotated[OllamaProvider, Depends(get_ollama_provider)],
) -> dict[str, Any]:
    cfg = provider.load_config()
    conn = await provider.test_connection()
    return {
        "provider": cfg.provider,
        "model_name": cfg.model_name,
        "tool_calling_enabled": cfg.tool_calling_enabled,
        "connection": conn,
    }


@router.get("")
def get_llm_settings(
    provider: Annotated[OllamaProvider, Depends(get_ollama_provider)],
    _user: Annotated[AuthenticatedUser, Depends(require_roles("admin"))],
) -> dict[str, Any]:
    return provider.public_config()


@router.put("")
async def update_llm_settings(
    body: LLMConfigUpdate,
    provider: Annotated[OllamaProvider, Depends(get_ollama_provider)],
    _user: Annotated[AuthenticatedUser, Depends(require_roles("admin"))],
) -> dict[str, Any]:
    try:
        # Test the draft without changing the active provider. Production requires an installed model.
        draft = provider.draft_config(body)
        if provider._settings.app_env.lower() == "production":
            models = await provider.list_models(draft)
            if not draft.model_name or draft.model_name not in models:
                raise SSRFValidationError("Select a model returned by the connected Ollama server.")
        saved = provider.save_config(body)
    except SSRFValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail="Could not validate Ollama connection. Check tunnel and credentials.") from exc
    return provider.public_config(saved)

@router.post("/discover")
async def discover_draft_models(
    body: LLMConfigUpdate,
    provider: Annotated[OllamaProvider, Depends(get_ollama_provider)],
    _user: Annotated[AuthenticatedUser, Depends(require_roles("admin"))],
) -> dict[str, Any]:
    try:
        draft = provider.draft_config(body)
        models = await provider.list_models(draft)
        return {"status": "connected", "models": models, "model_count": len(models)}
    except SSRFValidationError as exc:
        raise HTTPException(400, str(exc)) from exc
    except Exception as exc:
        raise HTTPException(502, "Ollama tunnel unreachable or credentials invalid.") from exc

@router.get("/status")
def llm_status(
    provider: Annotated[OllamaProvider, Depends(get_ollama_provider)],
    _user: Annotated[AuthenticatedUser, Depends(require_roles("treasury_analyst", "treasury_approver", "auditor", "admin"))],
) -> dict[str, Any]:
    cfg = provider.load_config()
    return {"configured": bool(cfg.model_name), "model_name": cfg.model_name,
            "tool_calling_enabled": cfg.tool_calling_enabled, "timeout_seconds": cfg.timeout_seconds}



@router.post("/test")
async def test_llm_connection(
    provider: Annotated[OllamaProvider, Depends(get_ollama_provider)],
    _user: Annotated[AuthenticatedUser, Depends(require_roles("admin"))],
) -> dict[str, Any]:
    return await provider.test_connection()


@router.get("/models")
async def discover_llm_models(
    provider: Annotated[OllamaProvider, Depends(get_ollama_provider)],
    _user: Annotated[AuthenticatedUser, Depends(require_roles("admin"))],
) -> dict[str, Any]:
    try:
        models = await provider.list_models()
        return {"models": models}
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Could not discover Ollama models: {exc}",
        ) from exc


@router.post("/test-prompt")
async def test_llm_prompt(
    body: TestPromptRequest,
    provider: Annotated[OllamaProvider, Depends(get_ollama_provider)],
    _user: Annotated[AuthenticatedUser, Depends(require_roles("admin"))],
) -> dict[str, Any]:
    try:
        return await provider.test_prompt(body.prompt, expect_json=body.expect_json)
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"LLM prompt test failed: {exc}",
        ) from exc


@router.post("/test-tool")
async def test_llm_tool_calling(
    body: TestToolRequest,
    provider: Annotated[OllamaProvider, Depends(get_ollama_provider)],
    _user: Annotated[AuthenticatedUser, Depends(require_roles("admin"))],
) -> dict[str, Any]:
    try:
        return await provider.test_tool_calling(
            projected_balance=body.projected_balance,
            minimum_buffer=body.minimum_buffer,
        )
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"LLM tool-calling test failed: {exc}",
        ) from exc

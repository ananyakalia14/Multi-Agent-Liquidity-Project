from __future__ import annotations
from typing import Annotated, Any
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from app.agents.llm.groq_provider import GroqProvider
from app.core.config import Settings, get_settings
from app.core.jwt_auth import AuthenticatedUser, require_roles

router = APIRouter(prefix="/settings/llm", tags=["Groq inference"])
def get_provider(settings: Annotated[Settings, Depends(get_settings)]) -> GroqProvider:
    return GroqProvider(settings)

Admin = Annotated[AuthenticatedUser, Depends(require_roles("admin"))]
Provider = Annotated[GroqProvider, Depends(get_provider)]

class TestPromptRequest(BaseModel):
    prompt: str = Field(..., min_length=1, max_length=2000)
    expect_json: bool = False

class TestToolRequest(BaseModel):
    projected_balance: str = "70000000"
    minimum_buffer: str = "80000000"

@router.get("")
@router.get("/health")
def get_llm_settings(provider: Provider, _user: Admin) -> dict[str, Any]:
    return provider.public_config()

@router.get("/status")
def llm_status(provider: Provider):
    return provider.public_config()

@router.post("/test")
async def test_connection(provider: Provider, _user: Admin):
    return await provider.test_connection()

@router.post("/test-prompt")
async def test_prompt(body: TestPromptRequest, provider: Provider, _user: Admin):
    try:
        return await provider.test_prompt(body.prompt, expect_json=body.expect_json)
    except Exception:
        raise HTTPException(502, "Groq inference failed. Check credentials, model and quota.") from None

@router.post("/test-tool")
async def test_tool(body: TestToolRequest, provider: Provider, _user: Admin):
    try:
        return await provider.test_tool_calling(body.projected_balance, body.minimum_buffer)
    except Exception:
        raise HTTPException(502, "Groq tool test failed. Check model and quota.") from None

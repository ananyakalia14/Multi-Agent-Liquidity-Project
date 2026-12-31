from __future__ import annotations

import json
from decimal import Decimal
from typing import Any
import httpx
from pydantic import BaseModel
from app.core.config import Settings

GROQ_URL = "https://api.groq.com/openai/v1"

class LLMConfig(BaseModel):
    provider: str = "groq"
    model_name: str
    temperature: float = 0.1
    num_predict: int = 1024
    timeout_seconds: float = 90
    tool_calling_enabled: bool = True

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



class GroqProvider:
    """Server-only provider; model and secret are managed through environment variables."""

    def __init__(self, settings: Settings):
        self._settings = settings

    def load_config(self) -> LLMConfig:
        return LLMConfig(model_name=self._settings.groq_model, timeout_seconds=self._settings.groq_timeout_seconds)

    def public_config(self) -> dict[str, Any]:
        return {**self.load_config().model_dump(), "configured": bool(self._settings.groq_api_key)}

    async def list_models(self) -> list[str]:
        if not self._settings.groq_api_key:
            raise ValueError("Groq API key is not configured.")
        async with httpx.AsyncClient(timeout=15, follow_redirects=False) as client:
            response = await client.get(GROQ_URL + "/models", headers={"Authorization": "Bearer " + self._settings.groq_api_key})
            response.raise_for_status()
        return [m["id"] for m in response.json().get("data", []) if isinstance(m, dict) and m.get("id")]

    async def test_connection(self) -> dict[str, Any]:
        try:
            models = await self.list_models()
            return {"reachable": True, "status": "connected", "configured_model_available": self.load_config().model_name in models, "model_count": len(models)}
        except (httpx.HTTPError, ValueError):
            return {"reachable": False, "status": "unreachable", "error": "Check Groq credentials, service availability and quota."}

    def get_chat_model(self, *, format_json: bool = False):
        from langchain_groq import ChatGroq
        if not self._settings.groq_api_key:
            raise ValueError("Groq API key is not configured.")
        cfg = self.load_config()
        model = ChatGroq(model=cfg.model_name, api_key=self._settings.groq_api_key,
                         temperature=cfg.temperature, max_tokens=cfg.num_predict,
                         timeout=cfg.timeout_seconds, max_retries=0)
        return model.bind(response_format={"type": "json_object"}) if format_json else model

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

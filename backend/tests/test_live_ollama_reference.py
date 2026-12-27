from __future__ import annotations

import json
import os
from uuid import uuid4

import pytest

from app.core.config import get_settings
from app.integrations.agentiqx.client import AgentiQXClient


def _ollama_ref_configured() -> bool:
    s = get_settings()
    flow_id = os.getenv("AGENTIQX_OLLAMA_REFERENCE_FLOW_ID", s.agentiqx_ollama_reference_flow_id).strip()
    invoke_url = os.getenv(
        "AGENTIQX_OLLAMA_REFERENCE_INVOKE_URL", s.agentiqx_ollama_reference_invoke_url
    ).strip()
    api_key = os.getenv("AGENTIQX_API_KEY", s.agentiqx_api_key).strip()
    if not (invoke_url and api_key):
        return False
    if "{flow_id}" in invoke_url and not flow_id:
        return False
    return True


@pytest.mark.integration
@pytest.mark.skipif(
    not _ollama_ref_configured(),
    reason="AGENTIQX_OLLAMA_REFERENCE_FLOW_ID / INVOKE_URL / API_KEY not configured.",
)
@pytest.mark.asyncio
async def test_live_ollama_reference_text_generation() -> None:
    prompt = (
        "Explain the difference between available liquidity and projected closing balance "
        "in banking treasury operations. Return a concise professional explanation."
    )
    run_id = f"RUN-OLLAMA-TEXT-{uuid4().hex[:8].upper()}"
    client = AgentiQXClient(get_settings())
    env, http_status, ext_id = await client.invoke_workflow(
        "ollama_reference",
        payload={},
        run_id=run_id,
        raw_text_input=prompt,
    )
    print("\nOLLAMA_TEXT_HTTP:", http_status, "EXT_ID:", ext_id, "META:", env.execution_metadata)
    print("OLLAMA_TEXT_STATUS:", env.status, "ERRORS:", env.errors, "WARNINGS:", env.warnings)
    print("OLLAMA_TEXT_RESULT:", json.dumps(env.result)[:1200])

    assert http_status == 200
    assert env.status == "completed", f"Ollama reference failed: {env.errors}"
    raw_text = str(env.result.get("raw_output", json.dumps(env.result))).strip()
    assert len(raw_text) >= 20, f"Output too short / empty: {raw_text!r}"
    assert raw_text.lower() != prompt.lower(), "Model echoed prompt instead of generating."


@pytest.mark.integration
@pytest.mark.skipif(
    not _ollama_ref_configured(),
    reason="AGENTIQX_OLLAMA_REFERENCE_FLOW_ID / INVOKE_URL / API_KEY not configured.",
)
@pytest.mark.asyncio
async def test_live_ollama_reference_structured_json() -> None:
    prompt = (
        "Return ONLY valid JSON with no extra text using exactly these keys: "
        '{"concept": "available_liquidity", "explanation": "<concise string>", "example": "<concise string>"}'
    )
    run_id = f"RUN-OLLAMA-JSON-{uuid4().hex[:8].upper()}"
    client = AgentiQXClient(get_settings())
    env, http_status, ext_id = await client.invoke_workflow(
        "ollama_reference",
        payload={},
        run_id=run_id,
        raw_text_input=prompt,
    )
    print("\nOLLAMA_JSON_HTTP:", http_status, "EXT_ID:", ext_id, "META:", env.execution_metadata)
    print("OLLAMA_JSON_STATUS:", env.status, "ERRORS:", env.errors, "WARNINGS:", env.warnings)
    print("OLLAMA_JSON_RESULT:", json.dumps(env.result)[:1200])

    assert http_status == 200
    assert env.status == "completed", f"Ollama structured JSON failed: {env.errors}"
    assert "concept" in env.result, f"Missing 'concept' key in parsed JSON: {env.result}"
    assert isinstance(env.result.get("explanation"), str) and env.result["explanation"].strip()
    assert isinstance(env.result.get("example"), str) and env.result["example"].strip()

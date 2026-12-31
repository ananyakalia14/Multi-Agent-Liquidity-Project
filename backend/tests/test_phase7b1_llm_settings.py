import pytest
from app.agents.llm.groq_provider import GroqProvider, calculate_shortfall_tool_fn
from app.core.config import Settings

def test_groq_config_no_secret_exposure():
    provider = GroqProvider(Settings(groq_api_key="secret-test", groq_model="llama-3.3-70b-versatile"))
    cfg=provider.public_config()
    assert cfg["provider"] == "groq"
    assert cfg["configured"]
    assert "secret-test" not in str(cfg)

def test_shortfall_calculation():
    assert calculate_shortfall_tool_fn("70", "80")["shortfall"] == "10.00"

@pytest.mark.asyncio
async def test_missing_key():
    provider=GroqProvider(Settings(groq_api_key=""))
    assert not (await provider.test_connection())["reachable"]

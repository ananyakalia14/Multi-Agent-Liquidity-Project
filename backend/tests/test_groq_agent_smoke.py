from langchain_core.messages import AIMessage, ToolMessage
import pytest
from app.agents.definitions.liquidity_agent import create_liquidity_agent
from app.agents.definitions.stress_agent import create_stress_agent
from app.agents.definitions.funding_agent import create_funding_agent
from app.agents.definitions.treasury_agent import create_treasury_agent
from app.agents.schemas.agent_context import AgentContext
from app.agents.schemas.agent_request import AgentRequest
from app.agents.llm.groq_provider import GroqProvider
from app.core.config import Settings
from app.scripts.seed_synthetic_data import seed_dataset
from app.services.synthetic_data import generate_synthetic_dataset

class MockModel:
    def __init__(self, name):
        self.name=name
        self.called=False
    def bind_tools(self, tools):
        assert self.name in [tool.name for tool in tools]
        return self
    async def ainvoke(self, messages):
        if not self.called:
            self.called=True
            return AIMessage(content="",tool_calls=[{"id":"test_call","name":self.name,"args":{"entity_id":"BANK-DEMO-001"}}])
        assert isinstance(messages[-1], ToolMessage)
        return AIMessage(content="Retrieved simulation tool results.")

@pytest.mark.asyncio
@pytest.mark.parametrize("factory,tool,extra",[
    (create_liquidity_agent,"get_liquidity_position",{}),
    (create_stress_agent,"get_stress_assessment",{}),
    (create_funding_agent,"get_funding_sources",{}),
    (create_treasury_agent,"get_pending_approvals",{"authenticated_user":"test","authenticated_role":"treasury_analyst"}),
])
async def test_each_agent_shared_provider_tool_loop(db_session,factory,tool,extra,monkeypatch):
    seed_dataset(db_session,generate_synthetic_dataset(seed=42,history_days=45))
    provider=GroqProvider(Settings(groq_api_key="test-key"))
    monkeypatch.setattr(provider,"get_chat_model",lambda **kwargs:MockModel(tool))
    agent=factory(db=db_session,authorised_entity_id="BANK-DEMO-001",llm_provider=provider,**extra)
    request=AgentRequest(agent_id=agent.agent_id,input="Retrieve demo data",context=AgentContext(user_id="test",user_role="treasury_analyst",entity_id="BANK-DEMO-001"))
    result=await agent.run(request)
    assert result.status=="completed", result.error_message
    assert result.tool_calls_count==1

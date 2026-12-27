from __future__ import annotations

from typing import Any

from app.agents.base_agent import BaseAgent


class AgentRegistryError(Exception):
    """Raised on duplicate or unknown agent registration/lookup."""


class AgentRegistry:
    """Central registry for BaseAgent instances with isolated tool sets."""

    def __init__(self) -> None:
        self._agents: dict[str, BaseAgent] = {}

    def register(self, agent: BaseAgent) -> None:
        if agent.agent_id in self._agents:
            raise AgentRegistryError(f"Agent '{agent.agent_id}' is already registered.")
        self._agents[agent.agent_id] = agent

    def get(self, agent_id: str) -> BaseAgent:
        if agent_id not in self._agents:
            raise AgentRegistryError(f"Agent '{agent_id}' is not registered.")
        return self._agents[agent_id]

    def list_metadata(self) -> list[dict[str, Any]]:
        return [
            {
                "agent_id": a.agent_id,
                "agent_name": a.agent_name,
                "tools": [t.name for t in a.tool_registry.list_tools()],
                "max_iterations": a.max_iterations,
                "max_tool_calls": a.max_tool_calls,
            }
            for a in self._agents.values()
        ]

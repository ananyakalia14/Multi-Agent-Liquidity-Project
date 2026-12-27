from __future__ import annotations

import inspect
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from langchain_core.tools import StructuredTool
from pydantic import BaseModel, ValidationError


class ToolRegistryError(Exception):
    """Raised on duplicate or unknown tool registration/lookup."""


class ToolArgumentValidationError(ValueError):
    """Raised when LLM-supplied tool arguments fail Pydantic schema validation."""


@dataclass(frozen=True)
class RegisteredTool:
    name: str
    description: str
    args_schema: type[BaseModel]
    func: Callable[..., Any]

    def to_langchain_tool(self) -> StructuredTool:
        return StructuredTool.from_function(
            func=self.func,
            name=self.name,
            description=self.description,
            args_schema=self.args_schema,
        )

    async def execute_validated(self, raw_args: Any) -> Any:
        if not isinstance(raw_args, dict):
            raise ToolArgumentValidationError(
                f"Tool '{self.name}' arguments must be a JSON object, got {type(raw_args).__name__}."
            )
        try:
            validated = self.args_schema.model_validate(raw_args)
        except ValidationError as exc:
            raise ToolArgumentValidationError(
                f"Invalid arguments for tool '{self.name}': {exc.errors()}"
            ) from exc

        kwargs = validated.model_dump()
        if inspect.iscoroutinefunction(self.func):
            return await self.func(**kwargs)
        return self.func(**kwargs)


class ToolRegistry:
    """Isolated per-agent registry of explicitly permitted, schema-validated tools."""

    def __init__(self) -> None:
        self._tools: dict[str, RegisteredTool] = {}

    def register(self, tool: RegisteredTool) -> None:
        if tool.name in self._tools:
            raise ToolRegistryError(f"Tool '{tool.name}' is already registered.")
        self._tools[tool.name] = tool

    def get(self, name: str) -> RegisteredTool:
        if name not in self._tools:
            raise ToolRegistryError(f"Tool '{name}' is not registered for this agent.")
        return self._tools[name]

    def has(self, name: str) -> bool:
        return name in self._tools

    def list_tools(self) -> list[RegisteredTool]:
        return list(self._tools.values())

    def to_langchain_tools(self) -> list[StructuredTool]:
        return [t.to_langchain_tool() for t in self._tools.values()]

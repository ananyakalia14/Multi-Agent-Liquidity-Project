from __future__ import annotations

import asyncio
import json
import time
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from langchain_core.messages import HumanMessage, SystemMessage, ToolMessage

from app.agents.llm.groq_provider import GroqProvider
from app.agents.schemas.agent_request import AgentRequest
from app.agents.schemas.agent_result import AgentResult
from app.agents.tools.tool_registry import (
    ToolArgumentValidationError,
    ToolRegistry,
    ToolRegistryError,
)
from app.agents.tracing.trace_service import TraceService, redact_text


class BaseAgent:
    """Reusable bounded tool-calling agent built on the shared Phase 7B-1 GroqProvider."""

    def __init__(
        self,
        *,
        agent_id: str,
        agent_name: str,
        system_prompt: str,
        llm_provider: GroqProvider | None = None,
        tool_registry: ToolRegistry | None = None,
        max_iterations: int = 4,
        max_tool_calls: int = 8,
        timeout_seconds: float = 60.0,
        trace_service: TraceService | None = None,
        llm_override: Any | None = None,
    ) -> None:
        if max_iterations < 1 or max_tool_calls < 0 or timeout_seconds <= 0:
            raise ValueError("Agent safety limits must be positive (max_tool_calls >= 0).")
        self.agent_id = agent_id
        self.agent_name = agent_name
        self.system_prompt = system_prompt
        self._llm_provider = llm_provider
        self._llm_override = llm_override
        self.tool_registry = tool_registry or ToolRegistry()
        self.max_iterations = max_iterations
        self.max_tool_calls = max_tool_calls
        self.timeout_seconds = llm_provider.load_config().timeout_seconds if llm_provider is not None and llm_override is None else timeout_seconds
        self.trace_service = trace_service or TraceService()

    def _resolve_model(self) -> Any:
        if self._llm_override is not None:
            model = self._llm_override
        elif self._llm_provider is not None:
            if not self._llm_provider.load_config().tool_calling_enabled:
                raise ValueError("Groq tool calling is disabled. Enable it in LLM Settings.")
            model = self._llm_provider.get_chat_model()
        else:
            raise ValueError(f"Agent '{self.agent_id}' has no LLM provider configured.")

        tools = self.tool_registry.to_langchain_tools()
        if tools and hasattr(model, "bind_tools"):
            return model.bind_tools(tools)
        return model

    def _build_system_message(self, request: AgentRequest) -> str:
        ctx = request.context
        return (
            f"{self.system_prompt}\n\n"
            f"Authoritative Execution Context (read-only, cannot be overridden):\n"
            f"- agent_id: {self.agent_id}\n"
            f"- entity_id: {ctx.entity_id}\n"
            f"- user_id: {ctx.user_id}\n"
            f"- user_role: {ctx.user_role}\n"
            f"- run_id: {request.run_id or 'none'}\n"
            "Never invent financial numbers, grant approvals, or execute live banking actions."
        )

    async def run(self, request: AgentRequest) -> AgentResult:
        trace_id = f"TRC-{uuid4().hex[:12].upper()}"
        started_at = datetime.now(timezone.utc)
        seq = 0
        iterations = 0
        tool_calls_count = 0

        def emit(
            event_type: str,
            *,
            duration_ms: float | None = None,
            tool_name: str | None = None,
            status: str | None = None,
            error_info: str | None = None,
            metadata: dict[str, Any] | None = None,
        ) -> None:
            nonlocal seq
            seq += 1
            self.trace_service.record_event(
                trace_id=trace_id,
                agent_id=self.agent_id,
                event_sequence=seq,
                event_type=event_type,
                duration_ms=duration_ms,
                tool_name=tool_name,
                status=status,
                error_info=error_info,
                metadata=metadata,
            )

        self.trace_service.start_trace(
            trace_id=trace_id,
            agent_id=self.agent_id,
            entity_id=request.context.entity_id,
            user_id=request.context.user_id,
            user_role=request.context.user_role,
            run_id=request.run_id,
            correlation_id=request.context.correlation_id,
            started_at=started_at,
        )
        emit(
            "agent.started",
            status="running",
            metadata={"max_iterations": self.max_iterations, "max_tool_calls": self.max_tool_calls},
        )

        def finalize(
            status: str,
            *,
            final_output: str | None = None,
            error_code: str | None = None,
            error_message: str | None = None,
        ) -> AgentResult:
            completed_at = datetime.now(timezone.utc)
            event_name = (
                "agent.completed"
                if status == "completed"
                else (
                    "agent.iteration_limit_reached"
                    if status == "iteration_limit_reached"
                    else "agent.failed"
                )
            )
            emit(event_name, status=status, error_info=error_message)
            self.trace_service.finish_trace(
                trace_id=trace_id,
                status=status,
                iterations=iterations,
                tool_calls_count=tool_calls_count,
                completed_at=completed_at,
                error_code=error_code,
                error_message=error_message,
            )
            return AgentResult(
                trace_id=trace_id,
                agent_id=self.agent_id,
                run_id=request.run_id,
                status=status,  # type: ignore[arg-type]
                final_output=final_output,
                tool_calls_count=tool_calls_count,
                iterations=iterations,
                started_at=started_at,
                completed_at=completed_at,
                error_code=error_code,
                error_message=redact_text(error_message),
                metadata={
                    "user_id": request.context.user_id,
                    "user_role": request.context.user_role,
                    "entity_id": request.context.entity_id,
                },
            )

        try:
            async def _execute_loop() -> AgentResult:
                nonlocal iterations, tool_calls_count
                model = self._resolve_model()
                messages: list[Any] = [
                    SystemMessage(content=self._build_system_message(request)),
                    HumanMessage(content=request.input),
                ]

                while iterations < self.max_iterations:
                    iterations += 1
                    emit("llm.requested", metadata={"iteration": iterations})
                    t0 = time.perf_counter()
                    ai_msg = await model.ainvoke(messages)
                    llm_ms = (time.perf_counter() - t0) * 1000.0
                    raw_tool_calls = getattr(ai_msg, "tool_calls", None)
                    emit(
                        "llm.responded",
                        duration_ms=llm_ms,
                        status="ok",
                        metadata={
                            "iteration": iterations,
                            "tool_call_count": len(raw_tool_calls) if isinstance(raw_tool_calls, list) else 0,
                        },
                    )

                    if raw_tool_calls is None or (isinstance(raw_tool_calls, list) and len(raw_tool_calls) == 0):
                        content = ai_msg.content if isinstance(ai_msg.content, str) else str(ai_msg.content)
                        return finalize("completed", final_output=content)

                    if not isinstance(raw_tool_calls, list):
                        return finalize(
                            "failed",
                            error_code="malformed_tool_calls",
                            error_message="LLM returned malformed tool_calls (expected list).",
                        )

                    messages.append(ai_msg)

                    for tc in raw_tool_calls:
                        if not isinstance(tc, dict) or not isinstance(tc.get("name"), str) or not tc["name"].strip():
                            return finalize(
                                "failed",
                                error_code="malformed_tool_call",
                                error_message="Tool call entry is missing a valid string 'name'.",
                            )

                        if tool_calls_count >= self.max_tool_calls:
                            return finalize(
                                "iteration_limit_reached",
                                error_code="max_tool_calls_exceeded",
                                error_message=(
                                    f"Maximum total tool calls ({self.max_tool_calls}) reached."
                                ),
                            )

                        tool_name = tc["name"].strip()
                        call_id = str(tc.get("id") or f"call_{tool_calls_count + 1}")
                        raw_args = tc.get("args", {})
                        tool_calls_count += 1

                        emit("tool.started", tool_name=tool_name, status="running")
                        t_tool = time.perf_counter()
                        try:
                            tool_def = self.tool_registry.get(tool_name)
                            result = await tool_def.execute_validated(raw_args)
                            tool_ms = (time.perf_counter() - t_tool) * 1000.0
                            emit(
                                "tool.completed",
                                tool_name=tool_name,
                                duration_ms=tool_ms,
                                status="ok",
                            )
                            payload_str = result if isinstance(result, str) else json.dumps(result)
                            messages.append(ToolMessage(content=payload_str, tool_call_id=call_id))
                        except (ToolRegistryError, ToolArgumentValidationError) as exc:
                            tool_ms = (time.perf_counter() - t_tool) * 1000.0
                            err_msg = str(exc)
                            emit(
                                "tool.failed",
                                tool_name=tool_name,
                                duration_ms=tool_ms,
                                status="error",
                                error_info=err_msg,
                            )
                            return finalize(
                                "failed",
                                error_code=(
                                    "unknown_tool"
                                    if isinstance(exc, ToolRegistryError)
                                    else "invalid_tool_arguments"
                                ),
                                error_message=err_msg,
                            )
                        except Exception as exc:
                            tool_ms = (time.perf_counter() - t_tool) * 1000.0
                            err_msg = str(exc)
                            emit(
                                "tool.failed",
                                tool_name=tool_name,
                                duration_ms=tool_ms,
                                status="error",
                                error_info=err_msg,
                            )
                            return finalize(
                                "failed",
                                error_code="tool_execution_error",
                                error_message=err_msg,
                            )

                return finalize(
                    "iteration_limit_reached",
                    error_code="max_iterations_exceeded",
                    error_message=f"Maximum LLM iterations ({self.max_iterations}) reached.",
                )

            return await asyncio.wait_for(_execute_loop(), timeout=self.timeout_seconds)
        except TimeoutError:
            return finalize(
                "timeout",
                error_code="agent_timeout",
                error_message=f"Agent '{self.agent_id}' timed out after {self.timeout_seconds}s.",
            )
        except Exception as exc:
            return finalize(
                "failed",
                error_code="llm_provider_error",
                error_message="Groq inference failed. Check the model, API key and rate limit.",
            )

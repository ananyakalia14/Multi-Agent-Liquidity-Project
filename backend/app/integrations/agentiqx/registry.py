from __future__ import annotations

from dataclasses import dataclass

from app.core.config import Settings
from app.integrations.agentiqx.errors import AgentiQXNotConfiguredError
from app.schemas.envelopes import WorkflowKey

WORKFLOW_KEYS: tuple[WorkflowKey, ...] = (
    "integration",
    "wf1",
    "wf2",
    "wf3",
    "wf4",
    "ollama_reference",
)


@dataclass(frozen=True)
class WorkflowConfig:
    workflow_key: WorkflowKey
    flow_id: str
    invoke_url: str
    callback_url: str | None
    timeout_seconds: float
    max_retries: int
    retry_backoff_seconds: float

    @property
    def is_ready(self) -> bool:
        if not self.invoke_url:
            return False
        if "{flow_id}" in self.invoke_url and not self.flow_id:
            return False
        return True

    def resolved_invoke_url(self) -> str:
        """Resolve optional `{flow_id}` placeholder without inventing proprietary paths."""
        if not self.invoke_url:
            raise AgentiQXNotConfiguredError(
                f"Workflow '{self.workflow_key}' has no invoke URL configured "
                f"(set AGENTIQX_{self.workflow_key.upper()}_INVOKE_URL).",
                details={"workflow_key": self.workflow_key},
            )
        if "{flow_id}" in self.invoke_url:
            if not self.flow_id:
                raise AgentiQXNotConfiguredError(
                    f"Workflow '{self.workflow_key}' invoke URL contains '{{flow_id}}' "
                    f"but AGENTIQX_{self.workflow_key.upper()}_FLOW_ID is empty.",
                    details={"workflow_key": self.workflow_key},
                )
            return self.invoke_url.format(flow_id=self.flow_id)
        return self.invoke_url


class AgentiQXWorkflowRegistry:
    """Reads per-workflow AgentiQX configuration from Settings without hardcoding routes."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    def get(self, workflow_key: WorkflowKey) -> WorkflowConfig:
        s = self._settings
        mapping: dict[WorkflowKey, tuple[str, str]] = {
            "integration": (s.agentiqx_integration_flow_id, s.agentiqx_integration_invoke_url),
            "wf1": (s.agentiqx_wf1_flow_id, s.agentiqx_wf1_invoke_url),
            "wf2": (s.agentiqx_wf2_flow_id, s.agentiqx_wf2_invoke_url),
            "wf3": (s.agentiqx_wf3_flow_id, s.agentiqx_wf3_invoke_url),
            "wf4": (s.agentiqx_wf4_flow_id, s.agentiqx_wf4_invoke_url),
            "ollama_reference": (
                s.agentiqx_ollama_reference_flow_id,
                s.agentiqx_ollama_reference_invoke_url,
            ),
        }
        if workflow_key not in mapping:
            raise AgentiQXNotConfiguredError(
                f"Unknown workflow key '{workflow_key}'. Expected one of {WORKFLOW_KEYS}."
            )
        flow_id, invoke_url = mapping[workflow_key]
        raw_url = invoke_url.strip()

        callback_base = s.agentiqx_callback_base_url.strip().rstrip("/")
        callback_url = (
            f"{callback_base}{s.api_v1_prefix}/webhooks/agentiqx/{workflow_key}"
            if callback_base
            else None
        )

        return WorkflowConfig(
            workflow_key=workflow_key,
            flow_id=flow_id.strip(),
            invoke_url=raw_url,
            callback_url=callback_url,
            timeout_seconds=s.agentiqx_timeout_seconds,
            max_retries=s.agentiqx_max_retries,
            retry_backoff_seconds=s.agentiqx_retry_backoff_seconds,
        )

    def list_all(self) -> list[WorkflowConfig]:
        return [self.get(key) for key in WORKFLOW_KEYS]

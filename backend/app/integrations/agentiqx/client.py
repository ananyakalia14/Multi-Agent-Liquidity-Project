from __future__ import annotations

import asyncio
import json
from typing import Any

import httpx
from pydantic import ValidationError

from app.core.config import Settings
from app.integrations.agentiqx.errors import (
    AgentiQXAuthError,
    AgentiQXError,
    AgentiQXInvalidSchemaError,
    AgentiQXNotConfiguredError,
    AgentiQXRemoteError,
    AgentiQXTimeoutError,
    AgentiQXUnreachableError,
)
from app.integrations.agentiqx.registry import AgentiQXWorkflowRegistry, WorkflowConfig
from app.schemas.envelopes import (
    EnvelopeMetadata,
    WorkflowEnvelope,
    WorkflowErrorDetail,
    WorkflowKey,
    WorkflowResponseEnvelope,
)


class AgentiQXClient:
    """Configurable HTTP client for invoking external AgentiQX workflows.

    Design guarantees:
    - Never invents proprietary AgentiQX routes or flow IDs.
    - Never fabricates or mocks successful execution responses.
    - Never logs or leaks `AGENTIQX_API_KEY` in error details.
    """

    def __init__(
        self,
        settings: Settings,
        registry: AgentiQXWorkflowRegistry | None = None,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        self._settings = settings
        self.registry = registry or AgentiQXWorkflowRegistry(settings)
        self._external_client = http_client

    def _build_headers(self, idempotency_key: str | None = None) -> dict[str, str]:
        headers: dict[str, str] = {
            "Content-Type": "application/json",
            "Accept": "application/json",
        }
        api_key = self._settings.agentiqx_api_key.strip()
        if api_key:
            header_name = self._settings.agentiqx_auth_header.strip() or "Authorization"
            scheme = self._settings.agentiqx_auth_scheme.strip()
            headers[header_name] = f"{scheme} {api_key}".strip() if scheme else api_key
        if idempotency_key:
            headers["Idempotency-Key"] = idempotency_key
        return headers

    def get_workflow_configuration(self, workflow_key: WorkflowKey) -> WorkflowConfig:
        return self.registry.get(workflow_key)

    async def validate_agentiqx_connection(self) -> dict[str, Any]:
        """Check configuration readiness and, only if AGENTIQX_HEALTH_URL is set, probe it."""
        base_configured = bool(self._settings.agentiqx_base_url.strip())
        api_key_configured = bool(self._settings.agentiqx_api_key.strip())
        health_url = self._settings.agentiqx_health_url.strip()

        workflows_info = [
            {
                "workflow_key": cfg.workflow_key,
                "flow_id_configured": bool(cfg.flow_id),
                "invoke_url_configured": bool(cfg.invoke_url),
                "ready": cfg.is_ready,
                "note": (
                    None
                    if cfg.is_ready
                    else (
                        f"Set AGENTIQX_{cfg.workflow_key.upper()}_FLOW_ID to resolve '{{flow_id}}'."
                        if cfg.invoke_url and "{flow_id}" in cfg.invoke_url and not cfg.flow_id
                        else f"Set AGENTIQX_{cfg.workflow_key.upper()}_INVOKE_URL to enable live execution."
                    )
                ),
            }
            for cfg in self.registry.list_all()
        ]

        if not health_url:
            any_ready = any(w["ready"] for w in workflows_info)
            return {
                "status": "configured_no_health_url" if (any_ready and api_key_configured) else "not_configured",
                "base_url_configured": base_configured,
                "api_key_configured": api_key_configured,
                "auth_header": self._settings.agentiqx_auth_header,
                "auth_scheme": self._settings.agentiqx_auth_scheme,
                "health_check_performed": False,
                "reachable": None,
                "http_status_code": None,
                "message": (
                    "AGENTIQX_HEALTH_URL is not configured; live connectivity probe skipped."
                    if not any_ready
                    else "Workflow endpoint(s) configured, but AGENTIQX_HEALTH_URL is not set; live probe skipped."
                ),
                "workflows": workflows_info,
                "details": {},
            }

        try:
            async with self._get_client(self._settings.agentiqx_timeout_seconds) as client:
                response = await client.get(health_url, headers=self._build_headers())
        except httpx.TimeoutException as exc:
            return {
                "status": "unreachable",
                "base_url_configured": base_configured,
                "api_key_configured": api_key_configured,
                "auth_header": self._settings.agentiqx_auth_header,
                "auth_scheme": self._settings.agentiqx_auth_scheme,
                "health_check_performed": True,
                "reachable": False,
                "http_status_code": None,
                "message": f"AgentiQX health check timed out: {exc}",
                "workflows": workflows_info,
                "details": {},
            }
        except httpx.HTTPError as exc:
            return {
                "status": "unreachable",
                "base_url_configured": base_configured,
                "api_key_configured": api_key_configured,
                "auth_header": self._settings.agentiqx_auth_header,
                "auth_scheme": self._settings.agentiqx_auth_scheme,
                "health_check_performed": True,
                "reachable": False,
                "http_status_code": None,
                "message": f"AgentiQX health check failed: {exc}",
                "workflows": workflows_info,
                "details": {},
            }

        if response.status_code in (401, 403):
            status_label = "auth_failed"
            reachable = True
            message = f"AgentiQX rejected authentication (HTTP {response.status_code})."
        elif 200 <= response.status_code < 300:
            status_label = "healthy"
            reachable = True
            message = "AgentiQX health endpoint responded successfully."
        else:
            status_label = "degraded"
            reachable = True
            message = f"AgentiQX health endpoint returned HTTP {response.status_code}."

        return {
            "status": status_label,
            "base_url_configured": base_configured,
            "api_key_configured": api_key_configured,
            "auth_header": self._settings.agentiqx_auth_header,
            "auth_scheme": self._settings.agentiqx_auth_scheme,
            "health_check_performed": True,
            "reachable": reachable,
            "http_status_code": response.status_code,
            "message": message,
            "workflows": workflows_info,
            "details": {},
        }

    async def invoke_workflow(
        self,
        workflow_key: WorkflowKey,
        payload: dict[str, Any],
        run_id: str,
        *,
        entity_id: str = "BANK-DEMO-001",
        event_type: str | None = None,
        idempotency_key: str | None = None,
        raw_text_input: str | None = None,
    ) -> tuple[WorkflowResponseEnvelope, int | None, str | None]:
        """Invoke a configured AgentiQX workflow and return (envelope, http_status, external_exec_id)."""
        config = self.get_workflow_configuration(workflow_key)
        invoke_url = config.resolved_invoke_url()

        if not self._settings.agentiqx_api_key.strip():
            raise AgentiQXNotConfiguredError(
                "AGENTIQX_API_KEY is not configured. Add it to your local .env before live invocation.",
                details={"workflow_key": workflow_key},
            )

        envelope = WorkflowEnvelope(
            run_id=run_id,
            workflow_id=workflow_key,
            event_type=event_type or f"{workflow_key}_requested",
            entity_id=entity_id,
            payload=payload,
            metadata=EnvelopeMetadata(
                orchestration_mode=self._settings.orchestration_mode,
                idempotency_key=idempotency_key,
                callback_url=config.callback_url,
            ),
        )

        if self._settings.agentiqx_request_format == "langflow_run":
            if raw_text_input is not None:
                input_value = raw_text_input
            else:
                minimal_envelope: dict[str, Any] = {
                    "run_id": run_id,
                    "entity_id": entity_id,
                    "payload": payload,
                    "metadata": {
                        "source": "liquidityos_backend",
                        "version": "1.0",
                    },
                }
                input_value = json.dumps(minimal_envelope)
            request_body: dict[str, Any] = {
                "output_type": self._settings.agentiqx_output_type or "chat",
                "input_type": "text",
                "input_value": input_value,
                "session_id": run_id,
            }
        else:
            envelope_dict = envelope.model_dump(mode="json")
            if config.flow_id:
                envelope_dict.setdefault("flow_id", config.flow_id)
            request_body = envelope_dict

        headers = self._build_headers(idempotency_key=idempotency_key)
        last_error: AgentiQXError | None = None
        attempts = config.max_retries + 1

        for attempt in range(attempts):
            try:
                async with self._get_client(config.timeout_seconds) as client:
                    response = await client.post(invoke_url, json=request_body, headers=headers)
                parsed = self.handle_workflow_response(
                    response, run_id=run_id, workflow_key=workflow_key
                )
                ext_id = parsed.execution_metadata.get("execution_id") or parsed.execution_metadata.get(
                    "external_execution_id"
                )
                return parsed, response.status_code, (str(ext_id) if ext_id is not None else None)
            except AgentiQXError as exc:
                last_error = exc
                if not exc.retryable or attempt >= attempts - 1:
                    raise
                await asyncio.sleep(config.retry_backoff_seconds * (2**attempt))
            except httpx.TimeoutException as exc:
                last_error = AgentiQXTimeoutError(
                    f"AgentiQX workflow '{workflow_key}' timed out after {config.timeout_seconds}s.",
                    details={"workflow_key": workflow_key, "reason": str(exc)},
                )
                if attempt >= attempts - 1:
                    raise last_error from exc
                await asyncio.sleep(config.retry_backoff_seconds * (2**attempt))
            except httpx.HTTPError as exc:
                last_error = AgentiQXUnreachableError(
                    f"Could not reach AgentiQX endpoint for workflow '{workflow_key}': {exc}",
                    details={"workflow_key": workflow_key},
                )
                if attempt >= attempts - 1:
                    raise last_error from exc
                await asyncio.sleep(config.retry_backoff_seconds * (2**attempt))

        assert last_error is not None
        raise last_error

    async def get_execution_status(self, execution_id: str) -> WorkflowResponseEnvelope:
        """Poll an async AgentiQX execution when AGENTIQX_EXECUTION_STATUS_URL_TEMPLATE is set."""
        template = self._settings.agentiqx_execution_status_url_template.strip()
        if not template:
            raise AgentiQXNotConfiguredError(
                "AGENTIQX_EXECUTION_STATUS_URL_TEMPLATE is not configured for async status polling."
            )
        if not self._settings.agentiqx_api_key.strip():
            raise AgentiQXNotConfiguredError("AGENTIQX_API_KEY is not configured.")

        status_url = template.format(execution_id=execution_id)
        try:
            async with self._get_client(self._settings.agentiqx_timeout_seconds) as client:
                response = await client.get(status_url, headers=self._build_headers())
        except httpx.TimeoutException as exc:
            raise AgentiQXTimeoutError(
                f"Polling execution '{execution_id}' timed out.",
                details={"execution_id": execution_id},
            ) from exc
        except httpx.HTTPError as exc:
            raise AgentiQXUnreachableError(
                f"Could not reach AgentiQX status endpoint for '{execution_id}': {exc}",
                details={"execution_id": execution_id},
            ) from exc

        return self.handle_workflow_response(
            response, run_id="unknown", workflow_key="integration"
        )

    def handle_workflow_response(
        self,
        response: httpx.Response,
        *,
        run_id: str,
        workflow_key: str,
    ) -> WorkflowResponseEnvelope:
        """Validate HTTP status and parse JSON into strict WorkflowResponseEnvelope."""
        if response.status_code in (401, 403):
            raise AgentiQXAuthError(
                f"AgentiQX rejected credentials (HTTP {response.status_code}) for '{workflow_key}'.",
                http_status_code=response.status_code,
            )
        if response.status_code >= 500:
            raise AgentiQXRemoteError(
                f"AgentiQX returned server error HTTP {response.status_code} for '{workflow_key}'.",
                retryable=True,
                http_status_code=response.status_code,
            )
        if response.status_code >= 400:
            raise AgentiQXRemoteError(
                f"AgentiQX returned client error HTTP {response.status_code} for '{workflow_key}'.",
                retryable=False,
                http_status_code=response.status_code,
                details={"body_preview": response.text[:500]},
            )

        try:
            raw_json = response.json()
        except ValueError as exc:
            raise AgentiQXInvalidSchemaError(
                f"AgentiQX returned non-JSON response for '{workflow_key}'.",
                http_status_code=response.status_code,
                details={"body_preview": response.text[:500]},
            ) from exc

        if not isinstance(raw_json, dict):
            raise AgentiQXInvalidSchemaError(
                f"Expected JSON object from AgentiQX for '{workflow_key}', got {type(raw_json).__name__}.",
                http_status_code=response.status_code,
            )

        # Support native AgentiQX /api/v1/run/{flow_id} response shape honestly.
        if (
            self._settings.agentiqx_request_format == "langflow_run"
            and "status" not in raw_json
            and "outputs" in raw_json
        ):
            return self._parse_langflow_run_response(
                raw_json, run_id=run_id, workflow_key=workflow_key
            )

        # Normalize minimal async acknowledgement payloads if present, without inventing results.
        normalized = dict(raw_json)
        normalized.setdefault("run_id", run_id)
        normalized.setdefault("workflow_id", workflow_key)
        if "status" not in normalized:
            raise AgentiQXInvalidSchemaError(
                f"AgentiQX response for '{workflow_key}' is missing required 'status' field.",
                http_status_code=response.status_code,
                details={"keys": sorted(normalized.keys())},
            )

        try:
            return WorkflowResponseEnvelope.model_validate(normalized)
        except ValidationError as exc:
            raise AgentiQXInvalidSchemaError(
                f"AgentiQX response for '{workflow_key}' failed envelope schema validation.",
                http_status_code=response.status_code,
                details={"validation_errors": exc.errors()},
            ) from exc

    def _parse_langflow_run_response(
        self,
        raw_json: dict[str, Any],
        *,
        run_id: str,
        workflow_key: str,
    ) -> WorkflowResponseEnvelope:
        """Extract real text/JSON output from AgentiQX /api/v1/run/{flow_id} response."""
        outputs = raw_json.get("outputs")
        session_id = raw_json.get("session_id")
        extracted_texts: list[str] = []

        if isinstance(outputs, list):
            for outer in outputs:
                if not isinstance(outer, dict):
                    continue
                for inner in outer.get("outputs") or []:
                    if not isinstance(inner, dict):
                        continue
                    results = inner.get("results") or {}
                    message = results.get("message") if isinstance(results, dict) else None
                    text_obj = results.get("text") if isinstance(results, dict) else None
                    if isinstance(message, dict) and message.get("text") is not None:
                        extracted_texts.append(str(message["text"]))
                    elif (
                        isinstance(text_obj, dict)
                        and isinstance(text_obj.get("data"), dict)
                        and text_obj["data"].get("text") is not None
                    ):
                        extracted_texts.append(str(text_obj["data"]["text"]))
                    elif isinstance(results, dict) and "text" in results:
                        extracted_texts.append(str(results["text"]))
                    else:
                        msgs = inner.get("messages") or []
                        for m in msgs:
                            if isinstance(m, dict) and m.get("message") is not None:
                                extracted_texts.append(str(m["message"]))

        warnings: list[str] = []
        errors: list[WorkflowErrorDetail] = []
        status_value = "completed"
        result_payload: dict[str, Any] = {}
        if extracted_texts:
            combined = extracted_texts[-1].strip()
            # Strip optional Markdown JSON code fences returned by AgentiQX text outputs.
            if combined.startswith("```"):
                lines = combined.splitlines()
                if len(lines) >= 2 and lines[-1].strip().startswith("```"):
                    combined = "\n".join(lines[1:-1]).strip()
            try:
                parsed = json.loads(combined)
                if isinstance(parsed, dict):
                    inner_status = str(parsed.get("status", "")).lower()
                    if inner_status in ("error", "failed"):
                        status_value = "failed"
                        for err in parsed.get("errors") or []:
                            errors.append(
                                WorkflowErrorDetail(
                                    code="workflow_error",
                                    message=str(err),
                                    retryable=False,
                                )
                            )
                    elif inner_status in ("success", "completed"):
                        status_value = "completed"
                    elif inner_status in ("pending", "queued", "running"):
                        status_value = "running"
                    if "result" in parsed and "workflow_id" in parsed:
                        raw_inner_result = parsed.get("result")
                        result_payload = raw_inner_result if isinstance(raw_inner_result, dict) else {}
                        warnings.extend(str(w) for w in (parsed.get("warnings") or []))
                    else:
                        result_payload = parsed
                else:
                    result_payload = {"value": parsed}
            except ValueError:
                result_payload = {"raw_output": combined}
                warnings.append(
                    "AgentiQX output was plain text rather than JSON; preserved under 'raw_output'."
                )
        else:
            result_payload = {"raw_outputs": outputs}
            warnings.append(
                "No text message extracted from AgentiQX 'outputs'; raw structure preserved."
            )

        return WorkflowResponseEnvelope(
            run_id=run_id,
            workflow_id=workflow_key,
            status=status_value,  # type: ignore[arg-type]
            result=result_payload,
            warnings=warnings,
            errors=errors,
            execution_metadata={
                "session_id": session_id,
                "response_format": "langflow_run",
                "extracted_output_count": len(extracted_texts),
            },
        )

    def handle_workflow_error(
        self,
        error: Exception,
        *,
        run_id: str,
        workflow_key: str,
    ) -> WorkflowResponseEnvelope:
        """Convert any integration error into an honest, structured failure envelope."""
        if isinstance(error, AgentiQXError):
            status_map = {
                "not_configured": "not_configured",
                "auth_failed": "auth_failed",
                "timeout": "timeout",
                "unreachable": "unreachable",
                "invalid_schema": "invalid_schema",
            }
            status_value = status_map.get(error.code, "failed")
            return WorkflowResponseEnvelope(
                run_id=run_id,
                workflow_id=workflow_key,
                status=status_value,  # type: ignore[arg-type]
                errors=[
                    WorkflowErrorDetail(
                        code=error.code,
                        message=error.message,
                        retryable=error.retryable,
                        details={
                            **error.details,
                            **(
                                {"http_status_code": error.http_status_code}
                                if error.http_status_code is not None
                                else {}
                            ),
                        },
                    )
                ],
            )
        return WorkflowResponseEnvelope(
            run_id=run_id,
            workflow_id=workflow_key,
            status="failed",
            errors=[
                WorkflowErrorDetail(
                    code="unexpected_error",
                    message=str(error),
                    retryable=False,
                )
            ],
        )

    def _get_client(self, timeout_seconds: float):
        if self._external_client is not None:
            return _BorrowedAsyncClient(self._external_client)
        return httpx.AsyncClient(
            timeout=timeout_seconds,
            verify=self._settings.agentiqx_verify_ssl,
        )


class _BorrowedAsyncClient:
    """Async context manager wrapper so injected test clients are not closed prematurely."""

    def __init__(self, client: httpx.AsyncClient) -> None:
        self._client = client

    async def __aenter__(self) -> httpx.AsyncClient:
        return self._client

    async def __aexit__(self, *args: object) -> None:
        return None

from __future__ import annotations

from typing import Any


class AgentiQXError(Exception):
    """Base error for AgentiQX integration failures."""

    code: str = "agentiqx_error"
    retryable: bool = False
    http_status_code: int | None = None

    def __init__(
        self,
        message: str,
        *,
        code: str | None = None,
        retryable: bool | None = None,
        http_status_code: int | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        if code is not None:
            self.code = code
        if retryable is not None:
            self.retryable = retryable
        if http_status_code is not None:
            self.http_status_code = http_status_code
        self.details = details or {}

    def to_dict(self) -> dict[str, Any]:
        return {
            "code": self.code,
            "message": self.message,
            "retryable": self.retryable,
            "http_status_code": self.http_status_code,
            "details": self.details,
        }


class AgentiQXNotConfiguredError(AgentiQXError):
    code = "not_configured"
    retryable = False


class AgentiQXAuthError(AgentiQXError):
    code = "auth_failed"
    retryable = False


class AgentiQXTimeoutError(AgentiQXError):
    code = "timeout"
    retryable = True


class AgentiQXUnreachableError(AgentiQXError):
    code = "unreachable"
    retryable = True


class AgentiQXRemoteError(AgentiQXError):
    code = "remote_error"
    retryable = False


class AgentiQXInvalidSchemaError(AgentiQXError):
    code = "invalid_schema"
    retryable = False

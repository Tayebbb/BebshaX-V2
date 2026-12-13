"""Transport-neutral details for errors exposed to API clients."""
from __future__ import annotations

from typing import Any


class ApiError(Exception):
    """Domain or HTTP error rendered in the standard ErrorResponse envelope."""

    def __init__(
        self,
        status_code: int,
        code: str,
        message: str,
        *,
        details: list[dict[str, Any]] | None = None,
        retry_after_s: int | None = None,
        headers: dict[str, str] | None = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message
        self.details = details or []
        self.retry_after_s = retry_after_s
        self.headers = headers or {}


def validation_error(
    field: str,
    issue: str,
    message: str,
) -> ApiError:
    """Build a 422 VALIDATION_FAILED ApiError with one field detail."""
    return ApiError(
        422,
        "VALIDATION_FAILED",
        "Request failed validation.",
        details=[{"field": field, "issue": issue, "message": message}],
    )

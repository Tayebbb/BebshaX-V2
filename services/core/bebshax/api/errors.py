"""Standard API error envelope, request ID propagation, and exception handlers."""
from __future__ import annotations

from typing import Any
from uuid import uuid4

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse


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


def get_request_id(request: Request) -> str:
    """Return the active request ID, generating one if middleware hasn't run."""
    request_id = getattr(request.state, "request_id", None)
    if isinstance(request_id, str) and 1 <= len(request_id) <= 128:
        return request_id
    request_id = f"req_{uuid4().hex}"
    request.state.request_id = request_id
    return request_id


def error_response(
    request: Request,
    *,
    status_code: int,
    code: str,
    message: str,
    details: list[dict[str, Any]] | None = None,
    retry_after_s: int | None = None,
    headers: dict[str, str] | None = None,
) -> JSONResponse:
    """Build a JSONResponse matching ErrorResponse and attach X-Request-Id."""
    request_id = get_request_id(request)
    resp_headers = {"X-Request-Id": request_id, **(headers or {})}
    return JSONResponse(
        status_code=status_code,
        content={
            "error": {
                "code": code,
                "message": message,
                "details": details or [],
                "request_id": request_id,
                "retry_after_s": retry_after_s,
            }
        },
        headers=resp_headers,
    )


def register_api_error_handling(app: FastAPI) -> None:
    """Attach request ID middleware and standard ErrorResponse exception handlers."""

    @app.middleware("http")
    async def _request_id_middleware(request: Request, call_next):
        incoming = request.headers.get("X-Request-Id", "").strip()
        request_id = incoming if 1 <= len(incoming) <= 128 else f"req_{uuid4().hex}"
        request.state.request_id = request_id
        response = await call_next(request)
        response.headers.setdefault("X-Request-Id", request_id)
        return response

    @app.exception_handler(ApiError)
    async def _handle_api_error(request: Request, exc: ApiError) -> JSONResponse:
        return error_response(
            request,
            status_code=exc.status_code,
            code=exc.code,
            message=exc.message,
            details=exc.details,
            retry_after_s=exc.retry_after_s,
            headers=exc.headers,
        )

    @app.exception_handler(RequestValidationError)
    async def _handle_validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
        details = [
            {
                "field": ".".join(str(part) for part in err.get("loc", ())),
                "issue": err.get("type", "validation_error"),
                "message": err.get("msg", "Invalid value"),
            }
            for err in exc.errors()
        ]
        return error_response(
            request,
            status_code=422,
            code="VALIDATION_FAILED",
            message="Request failed validation.",
            details=details,
        )

    @app.exception_handler(HTTPException)
    async def _handle_http_exception(request: Request, exc: HTTPException) -> JSONResponse:
        code_map = {
            401: "UNAUTHENTICATED",
            403: "READ_ONLY_WORKSPACE",
            404: "NOT_FOUND",
            409: "INVALID_STATE",
            410: "RECORDING_EXPIRED",
            413: "PAYLOAD_TOO_LARGE",
            422: "VALIDATION_FAILED",
            429: "RATE_LIMITED",
            503: "UNAVAILABLE",
        }
        return error_response(
            request,
            status_code=exc.status_code,
            code=code_map.get(exc.status_code, "INTERNAL"),
            message=str(exc.detail) if exc.detail else "Request failed.",
        )

    @app.exception_handler(Exception)
    async def _handle_unexpected_error(request: Request, exc: Exception) -> JSONResponse:
        return error_response(
            request,
            status_code=500,
            code="INTERNAL",
            message="An unexpected internal error occurred.",
        )

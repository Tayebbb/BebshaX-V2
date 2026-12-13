"""Shared plain-text cleaning and validation helpers for /v1 endpoints."""
from __future__ import annotations

import json
from html.parser import HTMLParser
from typing import Any, TypeVar

from fastapi import Request
from pydantic import BaseModel, ValidationError

from bebshax.api.errors import ApiError


class _PlainTextHTMLParser(HTMLParser):
    """Extract visible text while stripping HTML tags and script/style contents."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._parts: list[str] = []
        self._ignored_depth = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.lower() in {"script", "style"}:
            self._ignored_depth += 1

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() in {"script", "style"} and self._ignored_depth > 0:
            self._ignored_depth -= 1

    def handle_data(self, data: str) -> None:
        if self._ignored_depth == 0:
            self._parts.append(data)

    def get_text(self) -> str:
        return "".join(self._parts)


def strip_html_and_trim(value: str) -> str:
    """Strip HTML tags/scripts and trim leading/trailing whitespace."""
    parser = _PlainTextHTMLParser()
    parser.feed(value)
    parser.close()
    return parser.get_text().strip()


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


def pydantic_validation_error(exc: ValidationError, *, prefix: str = "body") -> ApiError:
    """Convert a Pydantic ValidationError into a 422 VALIDATION_FAILED ApiError."""
    details: list[dict[str, Any]] = []
    for err in exc.errors():
        loc = err.get("loc", ())
        field = ".".join([prefix, *(str(part) for part in loc)]) if loc else prefix
        details.append(
            {
                "field": field,
                "issue": err.get("type", "validation_error"),
                "message": err.get("msg", "Invalid value"),
            }
        )
    return ApiError(
        422,
        "VALIDATION_FAILED",
        "Request failed validation.",
        details=details,
    )


ModelT = TypeVar("ModelT", bound=BaseModel)


async def parse_json_model(request: Request, model_cls: type[ModelT]) -> ModelT:
    """Parse a JSON object request body and validate it with a Pydantic model."""
    try:
        raw_body = await request.json()
    except (json.JSONDecodeError, ValueError) as exc:
        raise validation_error("body", "json_invalid", "Malformed JSON request body.") from exc

    if not isinstance(raw_body, dict):
        raise validation_error("body", "dict_type", "Request body must be a JSON object.")

    try:
        return model_cls.model_validate(raw_body)
    except ValidationError as exc:
        raise pydantic_validation_error(exc) from exc

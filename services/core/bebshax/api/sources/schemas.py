"""Pydantic response schemas for Sources and Source Chunks."""
from __future__ import annotations

from datetime import datetime
from typing import Any, Literal
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, field_validator

from bebshax.api.validation import strip_html_and_trim

SourceKind = Literal["URL", "FILE", "SEARCH"]
SourceStatus = Literal["PENDING", "READY", "FAILED"]


class SourceUrlCreate(BaseModel):
    """JSON payload for attaching a URL Source; client-supplied id is ignored (BR-9)."""

    model_config = ConfigDict(extra="forbid")

    id: Any = Field(default=None, exclude=True)
    kind: Literal["URL"]
    uri: str = Field(min_length=1, max_length=2048)
    title: str | None = Field(default=None, min_length=1, max_length=300)

    @field_validator("uri", mode="before")
    @classmethod
    def _trim_uri(cls, value: Any) -> Any:
        if isinstance(value, str):
            return value.strip()
        return value

    @field_validator("uri")
    @classmethod
    def _validate_http_url(cls, value: str) -> str:
        if any(ch.isspace() or ord(ch) < 32 for ch in value):
            raise ValueError("URL must not contain whitespace or control characters.")
        parsed = urlsplit(value)
        if parsed.scheme.lower() not in {"http", "https"}:
            raise ValueError("URL scheme must be http or https.")
        if not parsed.netloc or not parsed.hostname:
            raise ValueError("URL must include a valid host.")
        try:
            _ = parsed.port
        except ValueError as exc:
            raise ValueError("URL port is invalid.") from exc
        return value

    @field_validator("title", mode="before")
    @classmethod
    def _clean_title(cls, value: Any) -> Any:
        if isinstance(value, str):
            return strip_html_and_trim(value)
        return value


class SourceOut(BaseModel):
    """Public Source representation matching Source in OpenAPI."""

    id: str
    study_id: str
    workspace_id: str
    kind: SourceKind
    uri: str | None
    title: str
    content_hash: str | None
    status: SourceStatus
    bytes: int | None
    error_message: str | None
    fetched_at: datetime | None
    created_at: datetime


class SourcePageOut(BaseModel):
    """Cursor-paginated page of Sources matching SourcePage in OpenAPI."""

    items: list[SourceOut]
    next_cursor: str | None


class SourceChunkOut(BaseModel):
    """Public SourceChunk representation matching SourceChunk in OpenAPI."""

    id: str
    source_id: str
    workspace_id: str
    ordinal: int
    text: str
    char_start: int
    char_end: int
    created_at: datetime

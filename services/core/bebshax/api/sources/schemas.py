"""Pydantic response schemas for Sources and Source Chunks."""
from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel

SourceKind = Literal["URL", "FILE", "SEARCH"]
SourceStatus = Literal["PENDING", "READY", "FAILED"]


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

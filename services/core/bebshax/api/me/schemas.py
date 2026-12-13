"""Pydantic response schemas for /v1/me."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict


class UserOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    email: str
    display_name: str


class WorkspaceOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    name: str
    kind: Literal["PERSONAL", "DEMO"]
    read_only: bool


class MeResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    user: UserOut
    workspaces: list[WorkspaceOut]

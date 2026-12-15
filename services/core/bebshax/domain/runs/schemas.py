"""Pydantic request and response schemas for Runs."""
from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

RunCreateMode = Literal["LIVE", "LOCAL", "FAKE"]
RunMode = Literal["LIVE", "LOCAL", "FAKE", "REPLAY"]


class BudgetOverride(BaseModel):
    model_config = ConfigDict(extra="forbid")

    max_usd: float | None = Field(default=None, gt=0, le=50)
    max_calls: int | None = Field(default=None, ge=1)
    max_tokens: int | None = Field(default=None, ge=1000)


class RunCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    mode: RunCreateMode = "LIVE"
    seed: int | None = None
    budget: BudgetOverride | None = None


class RunBudget(BaseModel):
    model_config = ConfigDict(extra="forbid")

    max_usd: float
    max_calls: int
    max_tokens: int


class RunUsage(BaseModel):
    model_config = ConfigDict(extra="forbid")

    calls: int
    tokens_in: int
    tokens_out: int
    est_cost_usd: float


class RunFailure(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: str
    message: str
    node: str | None = None


class RunSummaryOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    study_id: str
    workspace_id: str
    mode: RunMode
    status: str
    seed: int
    plan_version: int
    usage: RunUsage
    degraded: bool
    failure: RunFailure | None
    cancel_requested: bool
    replayed_from_run_id: str | None
    last_seq: int
    version: int
    created_at: datetime
    updated_at: datetime


class RunOut(RunSummaryOut):
    plan: dict[str, Any] | None
    budget: RunBudget
    node_states: dict[str, str]


class RunSummaryPageOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[RunSummaryOut]
    next_cursor: str | None


class RunApproveRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    plan: dict[str, Any]
    plan_version: int = Field(ge=1)

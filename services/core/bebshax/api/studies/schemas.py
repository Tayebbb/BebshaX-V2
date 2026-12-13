"""Pydantic request and response schemas for Studies and Scenarios."""
from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from bebshax.api.validation import strip_html_and_trim

StudyLang = Literal["en", "bn"]
PersonaPackId = Literal["usa", "bn_in_proxy"]


def _clean_text(value: Any) -> Any:
    if isinstance(value, str):
        return strip_html_and_trim(value)
    return value


class MarketFacets(BaseModel):
    """Target market facet filters matching MarketFacets in OpenAPI."""

    model_config = ConfigDict(extra="forbid")

    region: str | None = Field(default=None, max_length=80)
    age_min: int | None = Field(default=None, ge=18, le=95)
    age_max: int | None = Field(default=None, ge=18, le=95)
    occupation_keywords: list[str] | None = Field(default=None, max_length=10)

    @field_validator("region", mode="before")
    @classmethod
    def _clean_region(cls, value: Any) -> Any:
        return _clean_text(value)

    @field_validator("occupation_keywords")
    @classmethod
    def _validate_keywords(cls, value: list[str] | None) -> list[str] | None:
        if value is None:
            return None
        cleaned: list[str] = []
        for item in value:
            text = strip_html_and_trim(item)
            if len(text) > 60:
                raise ValueError("Each occupation keyword must be at most 60 characters.")
            cleaned.append(text)
        return cleaned

    @model_validator(mode="after")
    def _check_age_range(self) -> "MarketFacets":
        if self.age_min is not None and self.age_max is not None and self.age_min > self.age_max:
            raise ValueError("age_min must be less than or equal to age_max.")
        return self


class ScenarioInput(BaseModel):
    """Scenario creation/replacement payload; client-supplied id is ignored (BR-9)."""

    model_config = ConfigDict(extra="forbid")

    id: Any = Field(default=None, exclude=True)
    label: str = Field(min_length=1, max_length=80)
    description: str = Field(min_length=1, max_length=500)

    @field_validator("label", "description", mode="before")
    @classmethod
    def _clean_fields(cls, value: Any) -> Any:
        return _clean_text(value)


def _validate_unique_scenario_labels(scenarios: list[ScenarioInput]) -> list[ScenarioInput]:
    seen: set[str] = set()
    for scenario in scenarios:
        key = scenario.label.casefold()
        if key in seen:
            raise ValueError("Scenario labels must be unique (case-insensitive) within a Study.")
        seen.add(key)
    return scenarios


class StudyCreate(BaseModel):
    """Study creation payload; client-supplied id is ignored (BR-9)."""

    model_config = ConfigDict(extra="forbid")

    id: Any = Field(default=None, exclude=True)
    title: str = Field(min_length=1, max_length=120)
    decision_question: str = Field(min_length=15, max_length=500)
    context: str | None = Field(default=None, max_length=4000)
    lang: StudyLang = "en"
    persona_pack: PersonaPackId = "usa"
    market: MarketFacets
    scenarios: list[ScenarioInput] = Field(min_length=1, max_length=3)

    @field_validator("title", "decision_question", "context", mode="before")
    @classmethod
    def _clean_fields(cls, value: Any) -> Any:
        return _clean_text(value)

    @field_validator("scenarios")
    @classmethod
    def _unique_scenario_labels(cls, scenarios: list[ScenarioInput]) -> list[ScenarioInput]:
        return _validate_unique_scenario_labels(scenarios)


class StudyPatch(BaseModel):
    """Partial Study update payload; client-supplied id is ignored (BR-9)."""

    model_config = ConfigDict(extra="forbid")

    id: Any = Field(default=None, exclude=True)
    title: str | None = Field(default=None, min_length=1, max_length=120)
    decision_question: str | None = Field(default=None, min_length=15, max_length=500)
    context: str | None = Field(default=None, max_length=4000)
    lang: StudyLang | None = None
    persona_pack: PersonaPackId | None = None
    market: MarketFacets | None = None
    scenarios: list[ScenarioInput] | None = Field(default=None, min_length=1, max_length=3)

    @field_validator("title", "decision_question", "context", mode="before")
    @classmethod
    def _clean_fields(cls, value: Any) -> Any:
        return _clean_text(value)

    @field_validator("scenarios")
    @classmethod
    def _unique_scenario_labels(cls, scenarios: list[ScenarioInput] | None) -> list[ScenarioInput] | None:
        if scenarios is not None:
            return _validate_unique_scenario_labels(scenarios)
        return None

    @model_validator(mode="after")
    def _validate_patch_fields(self) -> "StudyPatch":
        updatable = self.model_fields_set - {"id"}
        if not updatable:
            raise ValueError("At least one editable field must be provided.")
        for field in ("title", "decision_question", "lang", "persona_pack", "market", "scenarios"):
            if field in self.model_fields_set and getattr(self, field) is None:
                raise ValueError(f"{field} cannot be null.")
        return self


class ScenarioOut(BaseModel):
    """Persisted Scenario representation."""

    model_config = ConfigDict(extra="forbid")

    id: str
    position: int
    label: str
    description: str


class StudyOut(BaseModel):
    """Complete Study detail representation."""

    model_config = ConfigDict(extra="forbid")

    id: str
    workspace_id: str
    title: str
    decision_question: str
    context: str | None
    lang: StudyLang
    persona_pack: PersonaPackId
    market: dict[str, Any]
    scenarios: list[ScenarioOut]
    version: int
    has_runs: bool
    active_run_id: str | None
    created_at: datetime
    updated_at: datetime


class StudySummaryOut(BaseModel):
    """Compact Study summary returned by Workspace Study list endpoints."""

    model_config = ConfigDict(extra="forbid")

    id: str
    workspace_id: str
    title: str
    lang: StudyLang
    persona_pack: PersonaPackId
    scenario_count: int
    latest_run_status: str | None
    version: int
    created_at: datetime
    updated_at: datetime


class StudySummaryPageOut(BaseModel):
    """Cursor-paginated page of Study summaries."""

    model_config = ConfigDict(extra="forbid")

    items: list[StudySummaryOut]
    next_cursor: str | None

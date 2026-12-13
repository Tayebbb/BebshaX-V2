"""Transactional Study and Scenario persistence services."""
from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime
from typing import Any

from sqlalchemy import and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from bebshax.api.db import transaction
from bebshax.api.errors import ApiError
from bebshax.api.pagination import encode_cursor
from bebshax.api.workspaces import WorkspaceAccess
from bebshax.data.models.runs import Run
from bebshax.data.models.studies import Scenario, Study
from bebshax.data.repository import WorkspaceRepository

from .schemas import (
    ScenarioInput,
    ScenarioOut,
    StudyCreate,
    StudyOut,
    StudySummaryOut,
    StudySummaryPageOut,
)


def format_etag(version: int) -> str:
    """Format an integer Study version as a quoted HTTP ETag."""
    return f'"{version}"'


def _to_scenario_out(row: dict[str, Any]) -> ScenarioOut:
    return ScenarioOut(
        id=row["id"],
        position=row["position"],
        label=row["label"],
        description=row["description"],
    )


def to_study_out(
    study_row: dict[str, Any],
    scenario_rows: list[dict[str, Any]],
    *,
    has_runs: bool,
    active_run_id: str | None,
) -> StudyOut:
    ordered = sorted(scenario_rows, key=lambda item: item["position"])
    return StudyOut(
        id=study_row["id"],
        workspace_id=study_row["workspace_id"],
        title=study_row["title"],
        decision_question=study_row["decision_question"],
        context=study_row["context"],
        lang=study_row["lang"],
        persona_pack=study_row["persona_pack"],
        market=study_row["market"],
        scenarios=[_to_scenario_out(row) for row in ordered],
        version=study_row["version"],
        has_runs=has_runs,
        active_run_id=active_run_id,
        created_at=study_row["created_at"],
        updated_at=study_row["updated_at"],
    )


async def _insert_scenarios(
    repo: WorkspaceRepository,
    study_id: str,
    scenarios: Sequence[ScenarioInput],
) -> list[dict[str, Any]]:
    """Insert ordered Scenario rows for a Study."""
    rows: list[dict[str, Any]] = []
    for position, scenario in enumerate(scenarios, start=1):
        rows.append(
            await repo.add(
                Scenario,
                study_id=study_id,
                position=position,
                label=scenario.label,
                description=scenario.description,
            )
        )
    return rows


async def create_study(
    session: AsyncSession,
    access: WorkspaceAccess,
    payload: StudyCreate,
) -> StudyOut:
    """Atomically create a Study and its 1 to 3 Scenarios inside the Workspace."""
    repo = access.repository(session)
    market_data = payload.market.model_dump(exclude_none=True)

    async with transaction(session):
        study_row = await repo.add(
            Study,
            title=payload.title,
            decision_question=payload.decision_question,
            context=payload.context,
            market=market_data,
            lang=payload.lang,
            persona_pack=payload.persona_pack,
        )
        scenario_rows = await _insert_scenarios(repo, study_row["id"], payload.scenarios)

    return to_study_out(
        study_row,
        scenario_rows,
        has_runs=False,
        active_run_id=None,
    )


async def get_study(
    session: AsyncSession,
    access: WorkspaceAccess,
    study_id: str,
) -> StudyOut:
    """Load a Study with ordered Scenarios and Run-derived indicators."""
    repo = access.repository(session)
    study_row = await repo.get(Study, id=study_id)
    if study_row is None:
        raise ApiError(404, "NOT_FOUND", "Resource not found.")

    scenario_rows = await repo.list(Scenario, study_id=study_id)
    run_state = await repo.study_run_state(study_id)
    if run_state is None:
        raise ApiError(404, "NOT_FOUND", "Resource not found.")

    return to_study_out(
        study_row,
        scenario_rows,
        has_runs=bool(run_state["has_runs"]),
        active_run_id=run_state["active_run_id"],
    )


async def list_studies(
    session: AsyncSession,
    access: WorkspaceAccess,
    *,
    limit: int,
    cursor: tuple[datetime, str] | None,
) -> StudySummaryPageOut:
    """List Study summaries in a Workspace ordered by (created_at DESC, id DESC)."""
    scenario_count_sq = (
        select(func.count(Scenario.id))
        .where(
            Scenario.workspace_id == Study.workspace_id,
            Scenario.study_id == Study.id,
        )
        .correlate(Study)
        .scalar_subquery()
        .label("scenario_count")
    )
    latest_run_status_sq = (
        select(Run.status)
        .where(
            Run.workspace_id == Study.workspace_id,
            Run.study_id == Study.id,
        )
        .order_by(Run.created_at.desc(), Run.id.desc())
        .limit(1)
        .correlate(Study)
        .scalar_subquery()
        .label("latest_run_status")
    )

    conditions = [Study.workspace_id == access.workspace_id]
    if cursor is not None:
        cursor_ts, cursor_id = cursor
        conditions.append(
            or_(
                Study.created_at < cursor_ts,
                and_(Study.created_at == cursor_ts, Study.id < cursor_id),
            )
        )

    stmt = (
        select(
            Study.id,
            Study.workspace_id,
            Study.title,
            Study.lang,
            Study.persona_pack,
            Study.version,
            Study.created_at,
            Study.updated_at,
            scenario_count_sq,
            latest_run_status_sq,
        )
        .where(*conditions)
        .order_by(Study.created_at.desc(), Study.id.desc())
        .limit(limit + 1)
    )
    rows = (await session.execute(stmt)).mappings().all()
    has_more = len(rows) > limit
    page_rows = rows[:limit]

    items = [
        StudySummaryOut(
            id=row["id"],
            workspace_id=row["workspace_id"],
            title=row["title"],
            lang=row["lang"],
            persona_pack=row["persona_pack"],
            scenario_count=int(row["scenario_count"]),
            latest_run_status=row["latest_run_status"],
            version=row["version"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )
        for row in page_rows
    ]
    next_cursor = (
        encode_cursor(
            collection="studies",
            scope_id=access.workspace_id,
            created_at=page_rows[-1]["created_at"],
            item_id=page_rows[-1]["id"],
        )
        if has_more and page_rows
        else None
    )
    return StudySummaryPageOut(items=items, next_cursor=next_cursor)

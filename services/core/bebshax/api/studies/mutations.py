"""Optimistic concurrency, row locking, and transactional mutation services for Studies."""
from __future__ import annotations

import re
from typing import Any

from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession

from bebshax.api.errors import ApiError
from bebshax.api.validation import validation_error
from bebshax.api.workspaces import WorkspaceAccess
from bebshax.data.models.studies import Scenario, Study
from bebshax.data.repository import WorkspaceRepository

from .schemas import StudyOut, StudyPatch
from .service import to_study_out

_IF_MATCH_RE = re.compile(r'^(?P<raw>[1-9][0-9]*)|"(?P<quoted>[1-9][0-9]*)"$')
_RUN_LOCKED_FIELDS = frozenset({"lang", "persona_pack", "scenarios"})


def parse_if_match(header_value: str | None) -> int:
    """Parse If-Match as a positive integer raw string or properly quoted ETag."""
    if header_value is None:
        raise validation_error("header.if-match", "missing", "If-Match header is required.")
    match = _IF_MATCH_RE.fullmatch(header_value.strip())
    if match is None:
        raise validation_error(
            "header.if-match",
            "invalid_etag",
            'If-Match must be a positive integer or quoted ETag (e.g. 1 or "1").',
        )
    digits = match.group("raw") or match.group("quoted")
    return int(digits)


async def lock_study_for_update(repo: WorkspaceRepository, study_id: str) -> dict[str, Any]:
    """Acquire a transactional row lock (SELECT ... FOR UPDATE) on the target Study.

    Lock protocol (shared by Study PATCH/DELETE in BE-03 and Run creation in BE-04):
    1. Start/enter the database transaction before reading version or Run state.
    2. Call `lock_study_for_update(repo, study_id)` to lock the `study` row first.
    3. Read and validate `version` (If-Match) before checking `repo.study_run_state(study_id)`.
    4. Check active/past Run state and perform all Study/Scenario/Run writes in the same transaction.
    """
    study_row = await repo.get(Study, id=study_id, for_update=True)
    if study_row is None:
        raise ApiError(404, "NOT_FOUND", "Resource not found.")
    return study_row


async def _lock_and_validate_study(
    repo: WorkspaceRepository,
    study_id: str,
    *,
    expected_version: int,
    active_run_message: str,
) -> tuple[dict[str, Any], bool, str | None]:
    """Lock the Study row, validate version, and ensure no Run is active."""
    study_row = await lock_study_for_update(repo, study_id)

    if study_row["version"] != expected_version:
        raise ApiError(
            409,
            "VERSION_CONFLICT",
            f"Study version {expected_version} does not match current version {study_row['version']}.",
        )

    run_state = await repo.study_run_state(study_id)
    if run_state is None:
        raise ApiError(404, "NOT_FOUND", "Resource not found.")

    has_runs = bool(run_state["has_runs"])
    active_run_id = run_state["active_run_id"]
    if active_run_id is not None:
        raise ApiError(409, "INVALID_STATE", active_run_message)

    return study_row, has_runs, active_run_id


async def patch_study(
    session: AsyncSession,
    access: WorkspaceAccess,
    study_id: str,
    *,
    expected_version: int,
    payload: StudyPatch,
) -> StudyOut:
    """Apply a version-checked, Run-state-guarded partial update to a Study."""
    repo = access.repository(session)
    updatable_fields = payload.model_fields_set - {"id"}

    tx = session.begin_nested() if session.in_transaction() else session.begin()
    async with tx:
        study_row, has_runs, active_run_id = await _lock_and_validate_study(
            repo,
            study_id,
            expected_version=expected_version,
            active_run_message="Cannot modify a Study while a Run is active.",
        )
        if has_runs and (_RUN_LOCKED_FIELDS & updatable_fields):
            raise ApiError(
                409,
                "INVALID_STATE",
                "Cannot modify lang, persona_pack, or scenarios after a Run has been created.",
            )

        updates: dict[str, Any] = {"version": study_row["version"] + 1}
        for field in ("title", "decision_question", "context", "lang", "persona_pack"):
            if field in updatable_fields:
                updates[field] = getattr(payload, field)
        if "market" in updatable_fields and payload.market is not None:
            updates["market"] = payload.market.model_dump(exclude_none=True)

        updated_study = await repo.update(Study, updates, id=study_id)
        if updated_study is None:
            raise ApiError(404, "NOT_FOUND", "Resource not found.")

        if "scenarios" in updatable_fields and payload.scenarios is not None:
            await session.execute(
                delete(Scenario).where(
                    Scenario.workspace_id == access.workspace_id,
                    Scenario.study_id == study_id,
                )
            )
            scenario_rows: list[dict[str, Any]] = []
            for position, scenario in enumerate(payload.scenarios, start=1):
                scenario_rows.append(
                    await repo.add(
                        Scenario,
                        study_id=study_id,
                        position=position,
                        label=scenario.label,
                        description=scenario.description,
                    )
                )
        else:
            scenario_rows = await repo.list(Scenario, study_id=study_id)

    if session.in_transaction():
        await session.commit()

    return to_study_out(
        updated_study,
        scenario_rows,
        has_runs=has_runs,
        active_run_id=active_run_id,
    )


async def delete_study(
    session: AsyncSession,
    access: WorkspaceAccess,
    study_id: str,
    *,
    expected_version: int,
) -> None:
    """Cascade-delete an inactive Study after acquiring its row lock and checking version."""
    repo = access.repository(session)

    tx = session.begin_nested() if session.in_transaction() else session.begin()
    async with tx:
        await _lock_and_validate_study(
            repo,
            study_id,
            expected_version=expected_version,
            active_run_message="Cannot delete a Study while a Run is active.",
        )
        deleted = await repo.delete(Study, id=study_id)
        if not deleted:
            raise ApiError(404, "NOT_FOUND", "Resource not found.")

    if session.in_transaction():
        await session.commit()

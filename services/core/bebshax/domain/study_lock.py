"""Study row lock shared by Study mutations and Run acceptance."""
from __future__ import annotations

from typing import Any

from bebshax.data.models.studies import Study
from bebshax.data.repository import WorkspaceRepository
from bebshax.errors import ApiError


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

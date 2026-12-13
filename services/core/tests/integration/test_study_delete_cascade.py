"""PostgreSQL integration tests for Study deletion and full-graph cascades."""
from __future__ import annotations

import asyncio

from sqlalchemy import func, select

from bebshax.api.errors import ApiError
from bebshax.api.studies.mutations import delete_study
from bebshax.api.workspaces.access import WorkspaceAccess
from bebshax.data.models.runs import PersonaPack, Run, RunEvent, RunStep
from bebshax.data.models.sources import Source, SourceChunk
from bebshax.data.models.studies import Scenario, Study, User, Workspace
from bebshax.data.repository import WorkspaceRepository


async def _count(session, model, study_id: str | None = None, run_id: str | None = None) -> int:
    stmt = select(func.count()).select_from(model)
    if study_id is not None and hasattr(model, "study_id"):
        stmt = stmt.where(model.study_id == study_id)
    if run_id is not None and hasattr(model, "run_id"):
        stmt = stmt.where(model.run_id == run_id)
    return int((await session.execute(stmt)).scalar_one())


def test_study_delete_cascades_dependent_graph_and_rejects_preserve_it(baseline_sessions) -> None:
    async def exercise() -> None:
        async with baseline_sessions() as sessions:
            async with sessions() as session:
                async with session.begin():
                    user = (
                        await session.execute(
                            User.__table__.insert()
                            .values(firebase_uid="uid-del", email="del@example.com", display_name="Del")
                            .returning(User.id)
                        )
                    ).scalar_one()
                    ws_id = (
                        await session.execute(
                            Workspace.__table__.insert()
                            .values(owner_user_id=user, kind="PERSONAL", name="Personal")
                            .returning(Workspace.id)
                        )
                    ).scalar_one()
                    pack_id = (
                        await session.execute(
                            PersonaPack.__table__.insert()
                            .values(
                                slug="usa",
                                version=1,
                                dataset_revision="rev-1",
                                manifest={"count": 10},
                                uri="s3://packs/usa/1",
                                active=True,
                            )
                            .returning(PersonaPack.id)
                        )
                    ).scalar_one()

                    repo = WorkspaceRepository(session, ws_id)
                    study = await repo.add(
                        Study,
                        title="Cascade Study",
                        decision_question="Should we launch this new pricing tier now?",
                        market={"region": "US", "age_min": 25, "age_max": 45},
                    )
                    study_id = study["id"]
                    await repo.add(
                        Scenario,
                        study_id=study_id,
                        position=1,
                        label="Option A",
                        description="Launch at $20",
                    )
                    src = await repo.add(
                        Source,
                        study_id=study_id,
                        kind="URL",
                        uri="https://example.com/report",
                        title="Report",
                        content_hash="hash-1",
                        status="READY",
                        bytes=120,
                    )
                    await repo.add(
                        SourceChunk,
                        source_id=src["id"],
                        ordinal=0,
                        text="Relevant excerpt",
                        char_start=0,
                        char_end=16,
                    )
                    run = await repo.add(
                        Run,
                        study_id=study_id,
                        pack_id=pack_id,
                        study_snapshot={"title": "Cascade Study"},
                        mode="FAKE",
                        status="RUNNING",
                        seed=42,
                        budget={"max_tokens": 1000},
                        usage={"tokens": 0},
                    )
                    run_id = run["id"]
                    await repo.add(
                        RunStep,
                        run_id=run_id,
                        step_key="guard:1",
                        node="guard",
                        status="RUNNING",
                    )
                    await repo.add(
                        RunEvent,
                        run_id=run_id,
                        seq=1,
                        mode="FAKE",
                        type="run.started",
                        node="guard",
                        payload={"ok": True},
                    )

            access = WorkspaceAccess(
                workspace_id=ws_id,
                kind="PERSONAL",
                read_only=False,
                user_id=user,
            )

            # Active Run blocks deletion and preserves the entire graph
            async with sessions() as session:
                try:
                    await delete_study(session, access, study_id, expected_version=1)
                    raise AssertionError("Expected ApiError for active Run")
                except ApiError as exc:
                    assert exc.status_code == 409
                    assert exc.code == "INVALID_STATE"

            # Transition Run to terminal state, then delete -> full cascade
            async with sessions() as session:
                async with session.begin():
                    repo = WorkspaceRepository(session, ws_id)
                    await repo.update(Run, {"status": "PUBLISHED"}, id=run_id)

            async with sessions() as session:
                await delete_study(session, access, study_id, expected_version=1)

            async with sessions() as session:
                assert (await session.execute(select(Study).where(Study.id == study_id))).scalar_one_or_none() is None
                assert await _count(session, Scenario, study_id=study_id) == 0
                assert await _count(session, Source, study_id=study_id) == 0
                assert await _count(session, SourceChunk) == 0
                assert await _count(session, Run, study_id=study_id) == 0
                assert await _count(session, RunStep, run_id=run_id) == 0
                assert await _count(session, RunEvent, run_id=run_id) == 0

    asyncio.run(exercise())

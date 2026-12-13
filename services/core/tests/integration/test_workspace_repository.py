"""Exercise Workspace persistence through the public repository interface."""

import asyncio
from uuid import uuid4

import pytest
from sqlalchemy import insert, text
from sqlalchemy.exc import IntegrityError

from bebshax.data.models import Scenario, Source, SourceChunk, Study, User, Workspace
from bebshax.data.repository import WorkspaceRepository

STUDY = {"title": "Pricing Study", "decision_question": "Which price should we launch at?", "market": {}}


async def _create_workspace(session, *, name):
    uid = uuid4().hex
    user_id = await session.scalar(
        insert(User).values(firebase_uid=f"uid-{uid}", email=f"{uid}@example.com", display_name=name).returning(User.id)
    )
    return await session.scalar(
        insert(Workspace).values(kind="PERSONAL", name=name, owner_user_id=user_id).returning(Workspace.id)
    )


def test_studies_commit_rollback_and_workspace_isolation(baseline_sessions):
    async def exercise():
        async with baseline_sessions() as sessions:
            async with sessions.begin() as session:
                user = await session.scalar(insert(User).values(
                    firebase_uid="firebase-example", email="user@example.com", display_name="Example",
                ).returning(User.id))
                workspace_id = await session.scalar(insert(Workspace).values(
                    kind="PERSONAL", name="Personal", owner_user_id=user,
                ).returning(Workspace.id))
                other_id = await _create_workspace(session, name="Demo")
                with pytest.raises(IntegrityError):
                    async with session.begin_nested():
                        await session.execute(insert(Workspace).values(
                            kind="PERSONAL", name="Duplicate", owner_user_id=user,
                        ))
                with pytest.raises(IntegrityError):
                    async with session.begin_nested():
                        await session.execute(insert(Workspace).values(kind="PERSONAL", name="Ownerless"))
                with pytest.raises(IntegrityError):
                    async with session.begin_nested():
                        await session.execute(insert(User).values(
                            firebase_uid="firebase-example", email="another@example.com", display_name="Duplicate",
                        ))
                repo = WorkspaceRepository(session, workspace_id)
                for market in ({"age_min": 17}, {"age_max": "40"}, {"age_min": 40, "age_max": 39}):
                    with pytest.raises(IntegrityError):
                        async with session.begin_nested():
                            await repo.add(Study, **(STUDY | {"market": market}))
                study = await repo.add(Study, **STUDY)
                study_id = study["id"]
                assert study_id.startswith("std_")
                assert (study["lang"], study["persona_pack"], study["version"]) == ("en", "usa", 1)
                scenario_values = {"study_id": study_id, "position": 1, "label": "Option A", "description": "Launch"}
                scenario = await repo.add(Scenario, **scenario_values)

                for changes in ({"label": "Option B"}, {"position": 2, "label": "OPTION A"}, {"position": 4}):
                    with pytest.raises(IntegrityError):
                        async with session.begin_nested():
                            await repo.add(Scenario, **(scenario_values | changes))

            async with sessions.begin() as session:
                repo = WorkspaceRepository(session, workspace_id)
                assert await repo.get(Study, id=study_id, for_update=True) == study
                assert await repo.list(Scenario, study_id=study_id) == [scenario]
                other = WorkspaceRepository(session, other_id)
                assert await other.get(Study, id=study_id) is None
                assert await other.list(Study) == []
                assert await other.update(Study, {"title": "Changed"}, id=study_id) is None
                assert not await other.delete(Study, id=study_id)
                with pytest.raises(ValueError, match="workspace_id"):
                    await other.add(Study, **STUDY, workspace_id=workspace_id)
                with pytest.raises(TypeError, match="data values"):
                    await repo.get(Study, id=text("SELECT id FROM study"))
                with pytest.raises(IntegrityError):
                    async with session.begin_nested():
                        await other.add(Scenario, **scenario_values)
                assert await repo.get(Study, id=study_id) == study

            async with sessions() as session:
                await session.begin()
                repo = WorkspaceRepository(session, workspace_id)
                temporary = await repo.add(Study, **STUDY)
                await repo.add(Scenario, **(scenario_values | {"study_id": temporary["id"]}))
                await session.rollback()

            async with sessions.begin() as session:
                repo = WorkspaceRepository(session, workspace_id)
                assert await repo.get(Study, id=temporary["id"]) is None
                assert await repo.list(Scenario, study_id=temporary["id"]) == []

    asyncio.run(exercise())


def test_source_search_offsets_and_workspace_scope(baseline_sessions):
    async def exercise():
        async with baseline_sessions() as sessions, sessions.begin() as session:
            workspace_id = await _create_workspace(session, name="Demo")
            other_id = await _create_workspace(session, name="Other Demo")
            repo = WorkspaceRepository(session, workspace_id)
            study = await repo.add(Study, **STUDY)
            source = await repo.add(Source, study_id=study["id"], kind="FILE", title="Bilingual sample")
            assert source["status"] == "PENDING" and source["content_hash"] is None
            failed = await repo.add(
                Source, study_id=study["id"], kind="FILE", title="Failed upload",
                status="FAILED", error_message="Extraction failed",
            )
            assert failed["error_message"] == "Extraction failed"
            await repo.update(Source, {"status": "READY", "content_hash": "sample-hash"}, id=source["id"])
            with pytest.raises(IntegrityError):
                async with session.begin_nested():
                    await repo.add(Source, study_id=study["id"], kind="FILE", title="Duplicate",
                                   content_hash="sample-hash")

            original = "আগে consumer চাহিদা"
            start = original.index("consumer")
            end = len(original)
            values = {"source_id": source["id"], "ordinal": 0, "text": original[start:end],
                      "char_start": start, "char_end": end}
            chunk = await repo.add(SourceChunk, **values)
            assert (chunk["char_start"], chunk["char_end"]) == (start, end)
            assert "consumer" in chunk["tsv"] and "চাহিদা" in chunk["tsv"]
            for invalid in ({}, {"ordinal": -1}, {"ordinal": 1, "char_end": start}):
                with pytest.raises(IntegrityError):
                    async with session.begin_nested():
                        await repo.add(SourceChunk, **(values | invalid))
            assert await repo.search_chunks(study["id"], "CONSUMER") == [chunk]
            assert await repo.search_chunks(study["id"], "চাহিদা") == [chunk]
            assert await repo.search_chunks(study["id"], "consumers") == []
            assert await WorkspaceRepository(session, other_id).search_chunks(study["id"], "consumer") == []
            assert await repo.delete(Source, id=source["id"])
            assert await repo.get(SourceChunk, id=chunk["id"]) is None

    asyncio.run(exercise())

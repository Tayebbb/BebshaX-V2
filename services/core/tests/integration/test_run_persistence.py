"""Verify pinned inputs and the application deletion graph on PostgreSQL."""

import asyncio
from datetime import datetime, timezone
from uuid import uuid4

import pytest
from sqlalchemy import insert, select
from sqlalchemy.exc import IntegrityError

from bebshax.data.models import (
    ApiIdempotency, Brief, Citation, Claim, Contradiction, ModelCall, PanelMember, PanelResponse,
    PanelStat, PersonaPack, Run, RunEvent, RunStep, Scenario, Source, SourceChunk, Study, User, Workspace,
)
from bebshax.data.repository import WorkspaceRepository


async def _pack(session, slug, version=1, active=True):
    pack = await session.scalar(insert(PersonaPack).values(
        slug=slug, version=version, dataset_revision="v1", manifest={}, uri="file:///pack", active=active,
    ).returning(PersonaPack))
    assert pack.versioned_id == f"{slug}@{version}"
    return pack


async def _workspace(session, name):
    uid = uuid4().hex
    user_id = await session.scalar(
        insert(User).values(firebase_uid=f"uid-{uid}", email=f"{uid}@example.com", display_name=name).returning(User.id)
    )
    return await session.scalar(
        insert(Workspace).values(kind="PERSONAL", name=name, owner_user_id=user_id).returning(Workspace.id)
    )


async def _study(repo, title):
    study = await repo.add(Study, title=title, decision_question="What should we launch?", market={})
    scenario = await repo.add(
        Scenario, study_id=study["id"], position=1, label="Option", description="Try a short pilot",
    )
    snapshot = {key: study[key] for key in (
        "version", "title", "decision_question", "context", "market", "lang", "persona_pack",
    )}
    snapshot["scenarios"] = [
        {key: scenario[key] for key in ("id", "position", "label", "description")}
    ]
    return study["id"], scenario["id"], snapshot


async def _claim(repo, run_id, claim_text):
    return await repo.add(
        Claim, run_id=run_id, type="EVIDENCE", section="EVIDENCE", hypothesis_id="h1",
        text=claim_text, support="SUPPORTED", node="evidence_analyst",
    )


def test_pinned_runs_and_deletion_graph(baseline_sessions):
    async def exercise():
        async with baseline_sessions() as sessions, sessions.begin() as session:
            workspace_id = await _workspace(session, "Primary")
            other = WorkspaceRepository(session, await _workspace(session, "Other"))
            repo = WorkspaceRepository(session, workspace_id)
            study_id, scenario_id, snapshot = await _study(repo, "Original Study")
            second_id, second_scenario, second_snapshot = await _study(repo, "Other Study")
            other_study, _, _ = await _study(other, "Other Workspace")

            assert await repo.study_run_state(study_id) == {"has_runs": False, "active_run_id": None}
            assert await other.study_run_state(study_id) is None

            pack = await session.scalar(select(PersonaPack).where(PersonaPack.slug == "usa", PersonaPack.active))
            assert pack is not None
            with pytest.raises(IntegrityError):
                async with session.begin_nested():
                    await _pack(session, "usa", version=9)
            with pytest.raises(IntegrityError):
                async with session.begin_nested():
                    await _pack(session, "usa", active=False)

            values = {"study_id": study_id, "study_snapshot": snapshot, "pack_id": pack.id,
                      "mode": "FAKE", "seed": 42, "budget": {}, "usage": {}}
            run = await repo.add(Run, **values)
            run_id = run["id"]
            assert run["event_seq"] == 0
            assert await repo.study_run_state(study_id) == {"has_runs": True, "active_run_id": run_id}
            second_values = values | {"study_id": second_id, "study_snapshot": second_snapshot, "mode": "LOCAL"}
            with pytest.raises(IntegrityError):
                async with session.begin_nested():
                    await repo.add(Run, **second_values)
            await repo.update(Run, {"status": "PUBLISHED"}, id=run_id)
            assert await repo.study_run_state(study_id) == {"has_runs": True, "active_run_id": None}
            second_run = await repo.add(Run, **second_values)
            with pytest.raises(IntegrityError):
                async with session.begin_nested():
                    await repo.add(Run, **(second_values | {
                        "mode": "REPLAY", "status": "PUBLISHED", "replayed_from_run_id": run_id,
                    }))
            replay = await repo.add(Run, **(values | {
                "mode": "REPLAY", "status": "PUBLISHED", "replayed_from_run_id": run_id,
            }))
            await repo.update(Study, {"title": "Edited", "version": 2}, id=study_id)
            await repo.update(Scenario, {"label": "Edited scenario"}, id=scenario_id)
            pack.active = False
            await session.flush()
            newer_pack = await _pack(session, "usa", version=9)
            persisted = await repo.get(Run, id=run_id)
            assert persisted["pack_id"] == pack.id and persisted["pack_id"] != newer_pack.id
            assert persisted["study_snapshot"] == replay["study_snapshot"] == snapshot
            with pytest.raises(ValueError, match="study_snapshot"):
                await repo.update(Run, {"study_snapshot": second_snapshot}, id=run_id)

            now = datetime.now(timezone.utc)
            idempotency = {"key": uuid4(), "endpoint": "POST /runs", "response_status": 202,
                           "response_body": {"id": run_id}, "expires_at": now}
            await repo.add(ApiIdempotency, **idempotency, study_id=study_id)
            await other.add(ApiIdempotency, **idempotency, study_id=other_study)
            with pytest.raises(IntegrityError):
                async with session.begin_nested():
                    await repo.add(ApiIdempotency, **idempotency, study_id=second_id)
            with pytest.raises(IntegrityError):
                async with session.begin_nested():
                    await repo.add(ApiIdempotency, **(idempotency | {"key": uuid4()}), study_id=other_study)
            event = await repo.add(RunEvent, run_id=run_id, seq=1, mode="FAKE",
                                   type="run.status_changed", node=None, payload={})
            assert event["schema_version"] == 1
            assert await repo.get(RunEvent, run_id=run_id, seq=1) == event

            panel = {"pack_id": pack.id, "rank": 1, "score": .9, "card": {}, "selection_meta": {}}
            persona_id = "per_" + "A" * 60
            await repo.add(PanelMember, run_id=run_id, persona_id=persona_id, **panel)
            await repo.add(PanelMember, run_id=second_run["id"], persona_id="per_Other", **panel)
            with pytest.raises(IntegrityError):
                async with session.begin_nested():
                    await repo.add(PanelMember, run_id=run_id, persona_id="per_Wrong",
                                   **(panel | {"pack_id": newer_pack.id}))
            call_values = {"step_key": "panel:1", "provider": "fake", "model": "fake", "prompt_id": "panel@1",
                           "tokens_in": 12, "tokens_out": 5, "latency_ms": 0, "status": "ok",
                           "cache_hit": False, "degraded": False}
            call = await repo.add(ModelCall, run_id=run_id, **call_values)
            other_call = await repo.add(ModelCall, run_id=second_run["id"], **call_values)
            assert await repo.get(RunStep, run_id=run_id, step_key="panel:1") is None
            await repo.add(RunStep, run_id=run_id, step_key="panel:1", node="panel_fanout", status="running")
            response_values = {"run_id": run_id, "study_id": study_id, "scenario_id": scenario_id,
                               "persona_id": persona_id, "variant": "BASE", "answers": [],
                               "valid": False, "model_call_id": call["id"]}
            response = await repo.add(PanelResponse, **response_values)
            assert response["id"].startswith("rsp_") and response["answers"] == []
            assert response["persona_id"] == persona_id
            for invalid in (
                {}, {"variant": "REORDER", "scenario_id": second_scenario}, {"persona_id": "per_Other"},
                {"variant": "REORDER", "model_call_id": other_call["id"]}, {"variant": "REORDER", "valid": True},
            ):
                with pytest.raises(IntegrityError):
                    async with session.begin_nested():
                        await repo.add(PanelResponse, **(response_values | invalid))
            stat = await repo.add(PanelStat, run_id=run_id, study_id=study_id, question_id="q1",
                                  variant="BASE", kind="DELTA", n=0, value={})
            assert stat["scenario_id"] is None and stat["n"] == 0
            with pytest.raises(IntegrityError):
                async with session.begin_nested():
                    await repo.add(PanelStat, run_id=run_id, study_id=second_id, question_id="q1",
                                   variant="BASE", kind="DELTA", n=0, value={})
            assert await repo.delete(ModelCall, id=call["id"])
            assert await repo.get(PanelResponse, id=response["id"]) == (response | {"model_call_id": None})
            await repo.add(ModelCall, run_id=run_id, **call_values)

            source = await repo.add(Source, study_id=study_id, kind="FILE", title="Research Notes")
            chunk = await repo.add(SourceChunk, source_id=source["id"], ordinal=0, text="Market evidence",
                                   char_start=0, char_end=15)
            claim = await _claim(repo, run_id, "Original published wording")
            counterclaim = await _claim(repo, run_id, "Alternative evidence")
            other_claim = await _claim(repo, second_run["id"], "A separate study's claim")
            citation = await repo.add(Citation, run_id=run_id, claim_id=claim["id"], target_kind="CHUNK",
                                      target_id=chunk["id"], char_start=0, char_end=6)
            assert "quote" not in citation
            contradiction = {"run_id": run_id, "claim_a_id": claim["id"], "explanation": "Different results"}
            with pytest.raises(IntegrityError):
                async with session.begin_nested():
                    await repo.add(Contradiction, **contradiction, claim_b_id=other_claim["id"])
            await repo.add(Contradiction, **contradiction, claim_b_id=counterclaim["id"])
            brief_values = {
                "run_id": run_id, "study_id": study_id, "sections": {"EVIDENCE": [claim["id"]]},
                "validation_plan": [], "claim_counts": {"SUPPORTED": 1}, "disclaimer": "Simulation",
                "attribution": "CC BY 4.0", "published_at": now,
            }
            brief = await repo.add(Brief, **brief_values)
            with pytest.raises(IntegrityError):
                async with session.begin_nested():
                    await repo.add(Brief, **brief_values)

            assert await repo.delete(Source, id=source["id"])
            assert await repo.get(SourceChunk, id=chunk["id"]) is None
            assert await repo.get(Citation, id=citation["id"]) == citation
            assert await repo.get(Claim, id=claim["id"]) == claim
            assert await repo.get(Brief, id=brief["id"]) == brief

            # Keep another Source and Chunk present for the Study cascade itself.
            source = await repo.add(Source, study_id=study_id, kind="URL", title="Remaining source")
            chunk = await repo.add(SourceChunk, source_id=source["id"], ordinal=0, text="Other",
                                   char_start=0, char_end=5)
            assert await repo.delete(Study, id=study_id)
            for model in (Scenario, Run, Source, ApiIdempotency, PanelResponse, PanelStat, Brief):
                assert await repo.list(model, study_id=study_id) == []
            for model in (RunEvent, RunStep, ModelCall, PanelMember, Claim, Citation, Contradiction):
                assert await repo.list(model, run_id=run_id) == []
            assert await repo.get(SourceChunk, id=chunk["id"]) is None
            assert await repo.get(Run, id=replay["id"]) is None
            assert await repo.get(Run, id=second_run["id"]) == second_run
            assert await other.get(ApiIdempotency, key=idempotency["key"]) is not None

    asyncio.run(exercise())

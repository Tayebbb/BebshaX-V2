"""BE-07 resolve_citation on real Postgres: chunks, panel stats and panel responses resolve only inside the
caller's workspace and Run; quotes are checked; everything else is NOT_FOUND. Output validates against the
tool contract."""
from __future__ import annotations

import asyncio
import json
from pathlib import Path

import httpx
from jsonschema import Draft202012Validator
from psycopg_pool import AsyncConnectionPool
from sqlalchemy import select

from bebshax.data.models import PanelMember, PanelResponse, PanelStat, Run, Scenario, SourceChunk
from bebshax.domain.runs.citations import PostgresCitationResolver, quote_matches
from bebshax.jobs import JobQueue, JobWorker, apply_migrations, default_handlers
from bebshax.tools.registry import Scope
from test_demo_workspace_and_access import _test_app
from test_evidence_search import _auth, _ingest, _start_run, _upload
from test_run_lifecycle import _study

TOOLS = json.loads((Path(__file__).resolve().parents[4] / "contracts/agent/tools.schema.json").read_text(encoding="utf-8"))
OUT = Draft202012Validator({**TOOLS["$defs"]["resolve_citation_out"], "$defs": TOOLS["$defs"]})
DOC = "Office workers report a usual lunch price in Dhaka of about 150 taka per meal."


def test_quote_matching_ignores_case_and_spacing():
    assert quote_matches("LUNCH   price", "a usual lunch price") and quote_matches(None, "x")
    assert not quote_matches("dinner price", "a usual lunch price")


def test_resolves_only_inside_the_run(baseline_sessions, disposable_database, monkeypatch):
    monkeypatch.setenv("SOURCE_INGESTION_ENABLED", "true")
    apply_migrations(disposable_database)

    async def exercise():
        async with baseline_sessions() as sessions, AsyncConnectionPool(disposable_database) as pool:
            queue = JobQueue(pool)
            app = _test_app(sessions)
            app.state.queue = queue
            worker = JobWorker(queue, handlers=default_handlers(session_factory=sessions, queue=queue),
                               kinds=("source.ingest",))
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test",
                                         headers=_auth("cite-owner")) as client:
                ws = (await client.get("/v1/me")).json()["workspaces"][0]["id"]
                study = await _study(client, ws)
                source = await _upload(client, study, "lunch.txt", DOC)
                await _ingest(sessions, queue, worker, 1)
                run_id = await _start_run(client, study)
            async with sessions.begin() as session:
                run = await session.scalar(select(Run).where(Run.id == run_id))
                scn = await session.scalar(select(Scenario.id).where(Scenario.study_id == run.study_id).limit(1))
                c = await session.scalar(select(SourceChunk).where(SourceChunk.source_id == source))
                chunk = type("Chunk", (), {"id": c.id, "char_start": c.char_start, "char_end": c.char_end})
                base = {"workspace_id": ws, "run_id": run_id}
                session.add(PanelMember(**base, persona_id="per_1", pack_id=run.pack_id, rank=1, score=1.0,
                                        card={}, selection_meta={}))
                await session.flush()
                session.add_all([
                    PanelResponse(**base, study_id=run.study_id, persona_id="per_1", scenario_id=scn, variant="BASE",
                                  answers=[{"question_id": "q1", "likert": 4}], valid=True),
                    PanelResponse(**base, study_id=run.study_id, persona_id="per_1", scenario_id=scn,
                                  variant="PARAPHRASE", answers=[], valid=False),
                    PanelStat(**base, id="st_q1S0B", study_id=run.study_id, question_id="q1", scenario_id=scn,
                              variant="BASE", kind="CI", n=24, value={"mean": 3.9, "lo": 3.5, "hi": 4.2, "level": 0.95}),
                ])

            resolve = PostgresCitationResolver(sessions)
            mine, stranger, other_run = Scope(ws, run_id), Scope("ws_stranger", run_id), Scope(ws, "run_Other")

            async def r(scope, **args):
                out = await resolve(args, scope)
                assert not list(OUT.iter_errors(out)), out
                return out

            ok = await r(mine, target_kind="CHUNK", target_id=chunk.id, quote="lunch PRICE in Dhaka")
            assert ok["resolved"] and ok["text"] == DOC and (ok["char_start"], ok["char_end"]) == (chunk.char_start, chunk.char_end)
            assert (await r(mine, target_kind="CHUNK", target_id=chunk.id, quote="200 taka"))["reason"] == "QUOTE_MISMATCH"
            stat = await r(mine, target_kind="PANEL_STAT", target_id="st_q1S0B")
            assert stat["resolved"] and stat["stat"]["value"]["mean"] == 3.9 and stat["stat"]["n"] == 24
            assert (await r(mine, target_kind="RESPONSE", target_id=f"per_1:{scn}:BASE"))["resolved"]
            # invalid responses, wrong formats, unknown ids, other workspaces and other runs all look the same
            for scope, args in [(mine, {"target_kind": "RESPONSE", "target_id": f"per_1:{scn}:PARAPHRASE"}),
                                (mine, {"target_kind": "RESPONSE", "target_id": "per_1"}),
                                (mine, {"target_kind": "CHUNK", "target_id": "chk_missing"}),
                                (stranger, {"target_kind": "CHUNK", "target_id": chunk.id}),
                                (stranger, {"target_kind": "PANEL_STAT", "target_id": "st_q1S0B"}),
                                (other_run, {"target_kind": "PANEL_STAT", "target_id": "st_q1S0B"}),
                                (stranger, {"target_kind": "RESPONSE", "target_id": f"per_1:{scn}:BASE"})]:
                assert await r(scope, **args) == {"resolved": False, "reason": "NOT_FOUND"}, args

    asyncio.run(exercise())


def test_critic_resolves_real_citations_in_a_fake_run(baseline_sessions, disposable_database, monkeypatch):
    """The Critic's resolve_citation calls hit Postgres: evidence claims citing real chunks pass resolution."""
    from langgraph.checkpoint.memory import InMemorySaver

    from bebshax.agents.fake_llm import FakeLLM
    from bebshax.agents.ports import FakePublishGate, MemoryStore
    from bebshax.agents.runner import ResearchRunner
    from bebshax.agents.runtime import Deps
    from bebshax.domain.sources.search import PostgresEvidenceSearch
    from bebshax.llm import Budget, Mode, RunContext
    from bebshax.tools.fakes import FakeTools
    from test_evidence_analyst_postgres import STUDY, _gateway

    monkeypatch.setenv("SOURCE_INGESTION_ENABLED", "true")
    apply_migrations(disposable_database)

    async def exercise():
        async with baseline_sessions() as sessions, AsyncConnectionPool(disposable_database) as pool:
            queue = JobQueue(pool)
            app = _test_app(sessions)
            app.state.queue = queue
            worker = JobWorker(queue, handlers=default_handlers(session_factory=sessions, queue=queue),
                               kinds=("source.ingest",))
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test",
                                         headers=_auth("critic-owner")) as client:
                ws = (await client.get("/v1/me")).json()["workspaces"][0]["id"]
                study = await _study(client, ws)
                await _upload(client, study, "lunch.txt", DOC)
                await _ingest(sessions, queue, worker, 1)
                run_id = await _start_run(client, study)
            store = MemoryStore()
            store.register_run(run_id, "FAKE")
            registry = FakeTools(store).registry()
            registry.impls["search_evidence"] = PostgresEvidenceSearch(sessions)
            registry.impls["resolve_citation"] = PostgresCitationResolver(sessions)
            llm = FakeLLM(search_script=[{"action": "SEARCH", "queries": ["lunch price Dhaka"], "reason": "Price."},
                                         {"action": "FINISH", "queries": [], "reason": "Enough."}])
            ctx = RunContext(run_id=run_id, mode=Mode.FAKE, budget=Budget(max_calls=400, max_tokens=10**8))
            deps = Deps(run_id=run_id, workspace_id=ws, gateway=_gateway(llm), llm_ctx=ctx, tools=registry,
                        store=store, data=store, gate=FakePublishGate())
            runner = ResearchRunner(deps, InMemorySaver())
            await runner.start({"mode": "FAKE", "seed": 7, "lang": "en", "persona_pack": "bn_in_proxy", "study": STUDY})
            await runner.approve()
            state = (await runner.app.aget_state(runner.config)).values
            verdicts = state["critique"]["claims"]
            cited = {c["ref"]: {x["target_id"] for x in c["citations"]} for c in state["evidence"]}
            real = [r for r, ids in cited.items() if ids and not ids & {"chk_MISSING"}]
            planted = [r for r, ids in cited.items() if "chk_MISSING" in ids]
            assert real and planted                         # FakeLLM plants one fabricated citation
            for r in real:                                  # real chunks resolve through Postgres
                assert verdicts[r].get("check") not in ("CITATION_RESOLUTION", "QUOTE_MATCH"), verdicts[r]
            for r in planted:                               # the fabricated one is caught
                assert verdicts[r] == {**verdicts[r], "check": "CITATION_RESOLUTION", "support": "UNSUPPORTED"}

    asyncio.run(exercise())

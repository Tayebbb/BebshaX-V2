"""Hybrid retrieval through the Source worker and Evidence Analyst registry."""
from __future__ import annotations

import asyncio

import httpx
from psycopg_pool import AsyncConnectionPool
from sqlalchemy import select, update

from bebshax.data.models import ModelCall, SourceChunk
from bebshax.domain.runs.model_calls import PostgresRunCallRecorder
from bebshax.domain.sources.embedding import EvidenceEmbeddings
from bebshax.domain.sources.embedding_jobs import SOURCE_EMBED_JOB_KIND, reconcile_source_embeddings
from bebshax.domain.sources.search import PostgresEvidenceSearch
from bebshax.jobs import JobQueue, apply_migrations
from bebshax.jobs.handlers import default_handlers
from bebshax.jobs.worker import JobWorker
from bebshax.llm import Budget, Gateway, GatewayConfig, Mode, Route, RunContext, Tier
from bebshax.llm.types import EmbedResult, FailureKind, ProviderError
from bebshax.tools.fakes import FakeTools
from bebshax.tools.registry import Scope

from test_demo_workspace_and_access import _test_app
from test_evidence_search import _auth, _ingest, _start_run, _upload
from test_run_lifecycle import _study


class ControlledEmbeddings:
    name = "gemini"

    def __init__(self):
        self.requests = []
        self.error = False
        self.bad_output = None

    async def embed(self, model, texts):
        assert model == "gemini-embedding-2"
        self.requests.append(texts)
        if self.error:
            raise ProviderError(FailureKind.AUTH, "private provider diagnostics")
        if self.bad_output == "dimension":
            return EmbedResult([[1.0]], 0)
        if self.bad_output == "count":
            return EmbedResult([], 0)
        return EmbedResult([
            [0.0, 1.0] + [0.0] * 766 if text == "picnic receipts" else [1.0, 0.0] + [0.0] * 766
            for text in texts
        ], 1)


def test_registry_falls_back_then_backfills_and_ranks_pinned_chunks(
    baseline_sessions, disposable_database, monkeypatch,
):
    monkeypatch.setenv("SOURCE_INGESTION_ENABLED", "true")
    apply_migrations(disposable_database)

    async def exercise():
        async with baseline_sessions() as sessions, AsyncConnectionPool(disposable_database) as pool:
            provider = ControlledEmbeddings()
            gateway = Gateway(GatewayConfig(routes={
                (Mode.LIVE, Tier.EMBED): [Route("gemini", "gemini-embedding-2")],
            }), {"gemini": provider})
            embeddings = EvidenceEmbeddings(gateway)
            queue = JobQueue(pool)
            handlers = default_handlers(session_factory=sessions, queue=queue, source_embeddings=embeddings)
            ingest = JobWorker(queue, handlers=handlers, kinds=("source.ingest",))
            indexing = JobWorker(queue, handlers=handlers, kinds=(SOURCE_EMBED_JOB_KIND,))
            app = _test_app(sessions)
            app.state.queue = queue

            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app), base_url="http://test", headers=_auth("hybrid-owner"),
            ) as client:
                workspace = (await client.get("/v1/me")).json()["workspaces"][0]["id"]
                gateway.recorder = PostgresRunCallRecorder(sessions, workspace)
                study = await _study(client, workspace)
                lexical = await _upload(client, study, "receipts.txt", "picnic receipts")
                semantic = await _upload(client, study, "trip.txt", "ভ্রমণের খরচ")
                await _ingest(sessions, queue, ingest, 2)
                run = await _start_run(client, study)
                later = await _upload(client, study, "later.txt", "picnic picnic picnic")
                await _ingest(sessions, queue, ingest, 1)

                context = RunContext(run, Mode.LIVE, Budget(max_calls=10, max_tokens=500))
                paths = []
                registry = FakeTools(data=None).registry()

                async def search(*, enabled=True, workspace_id=workspace, **params):
                    registry.impls["search_evidence"] = PostgresEvidenceSearch(
                        sessions, embeddings=embeddings if enabled else None, run_context=context,
                        on_ranking=paths.append,
                    )
                    response = await registry.call(
                        "search_evidence", {"query": "picnic", **params}, Scope(workspace_id, run),
                        node="evidence_analyst",
                    )
                    return [hit["source_id"] for hit in response["hits"]]

                assert await search(enabled=False) == [lexical]
                assert await search() == [lexical]
                assert provider.requests == []

                assert await reconcile_source_embeddings(sessions, enabled=False) == 0
                assert await reconcile_source_embeddings(sessions, enabled=True) == 3
                provider.bad_output = "dimension"
                assert await indexing.run_once()
                assert await search() == [lexical]
                assert ["picnic"] not in provider.requests
                assert all(
                    source["status"] == "READY" for source in (await client.get(f"{study}/sources")).json()["items"]
                )

                provider.bad_output = None
                assert await indexing.run_once()
                assert await indexing.run_once()
                assert await reconcile_source_embeddings(sessions, enabled=True) == 0
                await asyncio.sleep(2.1)
                assert await indexing.run_once()
                async with sessions() as session:
                    assert (await session.scalars(select(ModelCall))).all() == []
                assert await search() == [lexical, semantic]
                assert paths[-1] == "hybrid"
                assert await search(k=1) == [lexical]
                assert await search(source_ids=[semantic, later]) == [semantic]
                assert await search(workspace_id="ws_foreign") == []
                assert context.budget.used_calls == 3


                provider.bad_output = "count"
                assert await search() == [lexical]
                assert paths[-1] == "full_text"
                provider.bad_output = None
                provider.error = True
                assert await search() == [lexical]
                assert paths[-1] == "full_text"
                assert context.budget.used_calls == 5
                async with sessions() as session:
                    calls = (await session.scalars(select(ModelCall))).all()
                    assert {entry.run_id for entry in calls} == {run}
                    assert [entry.status for entry in calls].count("ok") == 3
                    assert {entry.failure_kind for entry in calls if entry.status == "error"} == {
                        "AUTH", "INVALID_OUTPUT",
                    }

                key = f"source-embed:gemini-embedding-2:768:{semantic}"
                completed = await queue.get_by_idempotency_key(key)
                assert completed.status == "succeeded"
                async with sessions.begin() as session:
                    await session.execute(update(SourceChunk).where(
                        SourceChunk.source_id == semantic,
                    ).values(embedding=None, embedding_space=None))
                assert await reconcile_source_embeddings(sessions, enabled=True) == 0
                async with pool.connection() as connection:
                    await connection.execute(
                        "UPDATE jobs SET updated_at = NOW() - INTERVAL '2 hours' WHERE id = %s", (completed.id,),
                    )
                scheduled = await asyncio.gather(
                    reconcile_source_embeddings(sessions, enabled=True),
                    reconcile_source_embeddings(sessions, enabled=True),
                )
                assert sorted(scheduled) == [0, 1]
                retried = await queue.get_by_idempotency_key(key)
                assert retried.id == completed.id
                assert (retried.status, retried.attempts, retried.result) == ("queued", 0, None)

    asyncio.run(exercise())

"""Exercise the BE-06 recall report through the real PostgreSQL retrieval paths."""
import asyncio
import json
import os
from collections import Counter
from hashlib import blake2b

import httpx
from psycopg_pool import AsyncConnectionPool
import pytest
from sqlalchemy import select, update

from bebshax.data.models import Run, SourceChunk
from bebshax.domain.sources.embedding import (
    EMBEDDING_DIMENSIONS, EMBEDDING_ROUTE, EvidenceEmbeddings, configured_evidence_embeddings, missing_embedding,
)
from bebshax.domain.sources.embedding_jobs import SOURCE_EMBED_JOB_KIND, reconcile_source_embeddings
from bebshax.jobs import JobQueue, apply_migrations
from bebshax.jobs.handlers import default_handlers
from bebshax.jobs.worker import JobWorker
from bebshax.llm import Gateway, GatewayConfig, Mode, Tier
from bebshax.llm.types import EmbedResult
from bebshax.tools.registry import Scope
from evals.be06.recall import evaluate, load_dataset
from test_demo_workspace_and_access import _test_app
from test_evidence_search import _auth, _ingest, _start_run, _upload
from test_run_lifecycle import _study


class ControlledEmbeddings:
    """Hash character trigrams without consulting relevance judgments."""

    name = "gemini"

    async def embed(self, model, texts):
        assert model == EMBEDDING_ROUTE.model
        vectors = []
        for text in texts:
            normalized = " " + " ".join(text.casefold().split()) + " "
            grams = Counter(normalized[index:index + 3] for index in range(len(normalized) - 2))
            vector = [0.0] * EMBEDDING_DIMENSIONS
            for gram, count in grams.items():
                bucket = int.from_bytes(blake2b(gram.encode(), digest_size=4).digest(), "big") % len(vector)
                vector[bucket] += count
            vectors.append(vector)
        return EmbedResult(vectors, 1)


def controlled_embeddings():
    return EvidenceEmbeddings(Gateway(
        GatewayConfig(routes={(Mode.LIVE, Tier.EMBED): [EMBEDDING_ROUTE]}),
        {"gemini": ControlledEmbeddings()},
    ))


@pytest.fixture
def benchmark_corpus(baseline_sessions, disposable_database, monkeypatch):
    monkeypatch.setenv("SOURCE_INGESTION_ENABLED", "true")
    apply_migrations(disposable_database)
    corpus, _, _ = load_dataset()

    async def measure(evaluate, embeddings, *, verification):
        async with baseline_sessions() as sessions, AsyncConnectionPool(disposable_database) as pool:
            queue = JobQueue(pool)
            handlers = default_handlers(session_factory=sessions, queue=queue, source_embeddings=embeddings)
            ingestion = JobWorker(queue, handlers=handlers, kinds=("source.ingest",))
            indexing = JobWorker(queue, handlers=handlers, kinds=(SOURCE_EMBED_JOB_KIND,))
            app = _test_app(sessions)
            app.state.queue = queue

            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app), base_url="http://test", headers=_auth("recall-owner"),
            ) as client:
                workspace = (await client.get("/v1/me")).json()["workspaces"][0]["id"]
                study = await _study(client, workspace)
                sources = {}
                for document in corpus:
                    label = document["id"]
                    source = await _upload(client, study, f"{label}.txt", document["text"])
                    sources[source] = document
                await _ingest(sessions, queue, ingestion, len(corpus))
                scope = Scope(workspace, await _start_run(client, study))

            labels_by_chunk = {}
            async with sessions.begin() as session:
                snapshot = await session.scalar(select(Run.study_snapshot).where(Run.id == scope.run_id))
                assert set(snapshot["ready_source_ids"]) == set(sources)
                chunks = (await session.scalars(select(SourceChunk).where(SourceChunk.source_id.in_(sources)))).all()
                assert len(chunks) == len(corpus)
                for chunk in chunks:
                    document = sources[chunk.source_id]
                    assert (chunk.ordinal, chunk.text) == (0, document["text"])
                    label = document["id"]
                    # Preserve production's chunk-ID tie-break with stable IDs in each disposable corpus.
                    chunk_id = f"chk_be06_{label}"
                    await session.execute(update(SourceChunk).where(SourceChunk.id == chunk.id).values(id=chunk_id))
                    labels_by_chunk[chunk_id] = label

            assert await reconcile_source_embeddings(sessions, enabled=True) == len(corpus)
            for _ in corpus:
                assert await indexing.run_once()
            async with sessions() as session:
                incomplete = (await session.scalars(
                    select(SourceChunk.id).where(SourceChunk.id.in_(labels_by_chunk), missing_embedding()),
                )).all()
                assert not incomplete, f"Source embedding backfill incomplete for {incomplete}"

            return await evaluate(sessions, scope, embeddings, labels_by_chunk, verification=verification)

    return measure


def test_measures_both_postgres_rankings_at_eight(benchmark_corpus):
    report = asyncio.run(benchmark_corpus(evaluate, controlled_embeddings(), verification=None))
    print(json.dumps(report, ensure_ascii=False, indent=2))

    assert report["k"] == 8
    assert len(report["queries"]) == 20
    assert report["eligibility"] == "controlled"
    assert report["meets_quality_gate"] is None
    assert all(row["full_text"]["ranking"] == "full_text" for row in report["queries"])
    assert all(row["hybrid"]["ranking"] == "hybrid" for row in report["queries"])


@pytest.mark.skipif(os.environ.get("BE06_EVAL_LIVE") != "1", reason="LIVE benchmark requires explicit opt-in")
def test_verified_live_recall_gate(benchmark_corpus):
    verification = os.environ.get("BE06_VERIFIED_ROUTE_REFERENCE", "").strip()
    assert verification, "Set BE06_VERIFIED_ROUTE_REFERENCE to the recorded independent LIVE route verification."
    embeddings = configured_evidence_embeddings()
    assert embeddings is not None, "Enable the compatible LIVE Gemini route before running the gate."
    report = asyncio.run(benchmark_corpus(evaluate, embeddings, verification=verification))
    print(json.dumps(report, ensure_ascii=False, indent=2))

    assert report["meets_quality_gate"], "Hybrid mean recall@8 must strictly exceed full-text mean recall@8."

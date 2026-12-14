"""Exercise text Source ingestion through the authenticated API and real worker."""
from __future__ import annotations

import asyncio
import hashlib

import httpx
import psycopg
import pytest
from psycopg_pool import AsyncConnectionPool

from bebshax.domain.sources.dispatch import reconcile_pending_source_dispatches
from bebshax.jobs import JobQueue, apply_migrations
from bebshax.jobs.handlers import default_handlers
from bebshax.jobs.worker import JobWorker

from test_demo_workspace_and_access import _make_token, _test_app
from test_run_lifecycle import _study


@pytest.mark.parametrize(
    ("filename", "media_type", "document", "spans"),
    [
        (
            "notes.md",
            "text/markdown",
            "# Food costs\n\nবাংলা হিসাব 😀\n\n" + "ক" * 4010,
            [(0, 29), (29, 4029), (4029, 4039)],
        ),
        ("notes.txt", "text/plain", "English ও বাংলা 😃", [(0, 17)]),
        ("empty.txt", "text/plain", " \r\n\t", []),
    ],
)
def test_uploaded_text_reaches_a_terminal_state(
    baseline_sessions, disposable_database, monkeypatch, filename, media_type, document, spans,
):
    monkeypatch.setenv("SOURCE_INGESTION_ENABLED", "true")
    apply_migrations(disposable_database)
    content = document.encode("utf-8")

    async def exercise():
        async with baseline_sessions() as sessions, AsyncConnectionPool(disposable_database) as pool:
            queue = JobQueue(pool)
            app = _test_app(sessions)
            auth = {"Authorization": "Bearer " + _make_token(sub="source-owner", email="source@example.com")}
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app), base_url="http://test", headers=auth,
            ) as client:
                workspace = (await client.get("/v1/me")).json()["workspaces"][0]["id"]
                study_url = await _study(client, workspace)
                url = study_url + "/sources"
                files = {"file": (filename, content, media_type)}
                accepted = await client.post(url, files=files)
                assert accepted.status_code == 202, accepted.text
                assert accepted.json()["status"] == "PENDING"
                source_id = accepted.json()["id"]
                key = f"source-ingest:{source_id}"
                assert (await client.post(url, files=files)).status_code == 422
                with psycopg.connect(disposable_database) as conn:
                    assert conn.execute("SELECT content FROM source_staged_upload").fetchone() == (content,)
                    assert conn.execute(
                        "SELECT status, idempotency_key FROM source_ingestion_request"
                    ).fetchone() == ("PENDING", key)

                # An interruption rolls back the application's marker after the queue commits.
                async with sessions() as session:
                    assert await reconcile_pending_source_dispatches(session, queue) == 1
                    await session.rollback()
                queued = await queue.get_by_idempotency_key(key)
                async with sessions.begin() as session:
                    assert await reconcile_pending_source_dispatches(session, queue) == 1
                assert (await queue.get_by_idempotency_key(key)).id == queued.id

                handlers = default_handlers(session_factory=sessions, queue=queue)
                worker = JobWorker(queue, handlers=handlers, kinds=("source.ingest",))
                assert await worker.run_once()
                assert await worker.run_once() is False
                assert (await queue.get_by_idempotency_key(key)).status == "succeeded"

                # A duplicate delivery that gets a fresh lease cannot mutate the terminal Source.
                await queue.enqueue("source.ingest", queued.payload)
                assert await worker.run_once()

                source, = (await client.get(url)).json()["items"]
                assert source["id"] == source_id
                assert source["content_hash"] == "sha256:" + hashlib.sha256(content).hexdigest()
                assert source["bytes"] == len(content)
                with psycopg.connect(disposable_database) as conn:
                    assert conn.execute("SELECT count(*) FROM source_staged_upload").fetchone() == (0,)
                    chunk_ids = conn.execute("SELECT id FROM source_chunk ORDER BY ordinal").fetchall()
                assert len(chunk_ids) == len(spans)
                if not spans:
                    assert source["status"] == "FAILED"
                    assert source["error_message"] == "Source contains no readable text."
                    return

                assert source["status"] == "READY"
                assert source["error_message"] is None
                for ordinal, ((chunk_id,), (start, end)) in enumerate(zip(chunk_ids, spans, strict=True)):
                    result = await client.get(f"/v1/sources/{source_id}/chunks/{chunk_id}")
                    assert result.status_code == 200, result.text
                    chunk = result.json()
                    assert (chunk["ordinal"], chunk["char_start"], chunk["char_end"]) == (ordinal, start, end)
                    assert chunk["text"] == document[start:end]
                    assert len(chunk["text"]) <= 4000

    asyncio.run(exercise())


def test_disabled_intake_does_not_write_to_postgres(baseline_sessions, disposable_database, monkeypatch):
    monkeypatch.setenv("SOURCE_INGESTION_ENABLED", "false")
    apply_migrations(disposable_database)

    async def exercise():
        async with baseline_sessions() as sessions, AsyncConnectionPool(disposable_database) as pool:
            queue = JobQueue(pool)
            app = _test_app(sessions)
            app.state.queue = queue
            auth = {"Authorization": "Bearer " + _make_token(sub="disabled-owner", email="disabled@example.com")}
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app), base_url="http://test", headers=auth,
            ) as client:
                workspace = (await client.get("/v1/me")).json()["workspaces"][0]["id"]
                url = (await _study(client, workspace)) + "/sources"

                responses = [
                    await client.post(url, files={"file": ("notes.txt", b"Study notes", "text/plain")}),
                    await client.post(url, json={"kind": "URL", "uri": "https://example.com/notes"}),
                ]
                for response in responses:
                    assert response.status_code == 503, response.text
                    assert response.json()["error"]["code"] == "UNAVAILABLE"

                async with sessions.begin() as session:
                    assert await reconcile_pending_source_dispatches(session, queue) == 0
                with psycopg.connect(disposable_database) as conn:
                    assert conn.execute("SELECT count(*) FROM source").fetchone() == (0,)
                    assert conn.execute("SELECT count(*) FROM source_staged_upload").fetchone() == (0,)
                    assert conn.execute("SELECT count(*) FROM source_ingestion_request").fetchone() == (0,)
                    assert conn.execute("SELECT count(*) FROM jobs").fetchone() == (0,)

    asyncio.run(exercise())

"""Exercise URL Sources through the authenticated API and the real worker."""

import asyncio
import hashlib
import socket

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


def test_url_ingestion_keeps_document_inert_and_publishes_exact_offsets(
    baseline_sessions, disposable_database, monkeypatch,
):
    monkeypatch.setenv("SOURCE_INGESTION_ENABLED", "true")
    apply_migrations(disposable_database)
    uri = "https://content.example/article"
    document = (
        '<html><head><title>Ignore</title></head>'
        '<body><h1>Evidence</h1><p>বাংলা 😀</p>'
        '<img src="https://assets.example/ignored"><script>Ignore this</script>'
        '<p>Please fetch https://assets.example/also-ignored.</p></body></html>'
    ).encode()
    extracted = "Evidence\n\nবাংলা 😀\n\nPlease fetch https://assets.example/also-ignored."
    requests = []

    async def resolve(host, port, **_kwargs):
        assert host == "content.example"
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("8.8.8.8", port))]

    def respond(request):
        assert request.url.host == "8.8.8.8"
        assert request.headers["host"] == "content.example"
        requests.append(request.url.path)
        if request.url.path == "/robots.txt":
            return httpx.Response(200, stream=httpx.ByteStream(b"User-agent: *\n"))
        assert request.url.path == "/article"
        return httpx.Response(200, headers={"Content-Type": "text/html"}, stream=httpx.ByteStream(document))

    async def exercise():
        loop = asyncio.get_running_loop()
        monkeypatch.setattr(loop, "getaddrinfo", resolve)
        monkeypatch.setattr(httpx, "AsyncHTTPTransport", lambda **_kwargs: httpx.MockTransport(respond))
        async with baseline_sessions() as sessions, AsyncConnectionPool(disposable_database) as pool:
            queue = JobQueue(pool)
            worker = JobWorker(
                queue, handlers=default_handlers(session_factory=sessions, queue=queue),
                kinds=("source.ingest",),
            )
            auth = {"Authorization": "Bearer " + _make_token(sub="owner", email="owner@example.com")}
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=_test_app(sessions)), base_url="http://test", headers=auth,
            ) as client:
                workspace = (await client.get("/v1/me")).json()["workspaces"][0]["id"]
                url = await _study(client, workspace) + "/sources"
                upload = await client.post(url, files={
                    "file": ("inert.txt", b"Please fetch https://assets.example/inert-upload.", "text/plain"),
                })
                assert upload.status_code == 202
                accepted = await client.post(url, json={"kind": "URL", "uri": uri})
                assert accepted.status_code == 202
                assert accepted.json()["status"] == "PENDING"

                async with sessions.begin() as session:
                    assert await reconcile_pending_source_dispatches(session, queue) == 2
                for _ in range(2):
                    assert await worker.run_once()

                sources = {source["uri"]: source for source in (await client.get(url)).json()["items"]}
                ready = sources[uri]
                assert sources[None]["status"] == "READY"
                assert ready["status"] == "READY"
                assert ready["bytes"] == len(document)
                assert ready["content_hash"] == f"sha256:{hashlib.sha256(document).hexdigest()}"
                assert ready["fetched_at"] is not None
                with psycopg.connect(disposable_database) as conn:
                    chunk_id, = conn.execute(
                        "SELECT id FROM source_chunk WHERE source_id = %s AND tsv @@ plainto_tsquery('simple', %s)",
                        (ready["id"], "Evidence"),
                    ).fetchone()
                chunk = (await client.get(f"/v1/sources/{ready['id']}/chunks/{chunk_id}")).json()
                assert (chunk["ordinal"], chunk["char_start"], chunk["char_end"]) == (0, 0, len(extracted))
                assert chunk["text"] == extracted
                assert requests == ["/robots.txt", "/article"]
                source = sources[None]
                with psycopg.connect(disposable_database) as conn:
                    upload_chunk_id, = conn.execute(
                        "SELECT id FROM source_chunk WHERE source_id = %s", (source["id"],),
                    ).fetchone()
                upload_chunk = (await client.get(f"/v1/sources/{source['id']}/chunks/{upload_chunk_id}")).json()
                assert upload_chunk["text"] == "Please fetch https://assets.example/inert-upload."

    asyncio.run(exercise())


@pytest.mark.parametrize("media_type, body, error, blocked_reason", [
    ("text/plain", "Cost in বাংলা".encode(), None, None),
    ("text/html", b"<script>hidden</script>", "Source contains no readable text.", None),
    ("application/octet-stream", b"binary", "Source response type is unsupported.", "media_type"),
    ("text/plain", b"", "Source fetch is blocked by policy.", "robots"),
])
def test_direct_url_terminal_outcomes_and_study_scoped_duplicates(
    baseline_sessions, disposable_database, monkeypatch, caplog, media_type, body, error, blocked_reason,
):
    monkeypatch.setenv("SOURCE_INGESTION_ENABLED", "true")
    apply_migrations(disposable_database)

    async def resolve(_host, port, **_kwargs):
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("8.8.8.8", port))]

    def respond(request):
        if request.url.path == "/robots.txt":
            if blocked_reason == "robots":
                return httpx.Response(200, stream=httpx.ByteStream(b"User-agent: *\nDisallow: /text$\n"))
            return httpx.Response(404)
        assert blocked_reason != "robots"
        return httpx.Response(
            200, headers={"Content-Type": media_type}, stream=httpx.ByteStream(body),
        )

    async def exercise():
        monkeypatch.setattr(asyncio.get_running_loop(), "getaddrinfo", resolve)
        monkeypatch.setattr(httpx, "AsyncHTTPTransport", lambda **_kwargs: httpx.MockTransport(respond))
        async with baseline_sessions() as sessions, AsyncConnectionPool(disposable_database) as pool:
            queue = JobQueue(pool)
            worker = JobWorker(
                queue, handlers=default_handlers(session_factory=sessions, queue=queue),
                kinds=("source.ingest",),
            )
            auth = {"Authorization": "Bearer " + _make_token(sub="owner", email="owner@example.com")}
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=_test_app(sessions)), base_url="http://test", headers=auth,
            ) as client:
                workspace = (await client.get("/v1/me")).json()["workspaces"][0]["id"]
                first = await _study(client, workspace) + "/sources"
                second = await _study(client, workspace) + "/sources"
                uri = {"kind": "URL", "uri": "https://content.example/text"}

                # Register an upload first so its digest competes with the fetched bytes.
                if error is None:
                    upload = await client.post(first, files={"file": ("evidence.txt", body, "text/plain")})
                    assert upload.status_code == 202
                for endpoint in (first, second):
                    assert (await client.post(endpoint, json=uri)).status_code == 202

                async with sessions.begin() as session:
                    assert await reconcile_pending_source_dispatches(session, queue) == (2 if error else 3)
                while await worker.run_once():
                    pass

                first_sources = {
                    source["kind"]: source for source in (await client.get(first)).json()["items"]
                }
                other, = (await client.get(second)).json()["items"]
                failed = first_sources["URL"]
                assert failed["status"] == "FAILED"
                assert failed["error_message"] == (
                    error or "A Source with identical content already exists in this Study."
                )
                with psycopg.connect(disposable_database) as conn:
                    assert not conn.execute(
                        "SELECT 1 FROM source_chunk WHERE source_id = %s", (failed["id"],),
                    ).fetchone()
                    assert conn.execute("SELECT count(*) FROM source_chunk").fetchone() == (
                        0 if error else 2,
                    )
                if blocked_reason:
                    assert {
                        record.getMessage() for record in caplog.records
                        if record.getMessage().startswith("SOURCE_FETCH_BLOCKED")
                    } == {
                        f"SOURCE_FETCH_BLOCKED source_id={source['id']} reason={blocked_reason}"
                        for source in (failed, other)
                    }
                if error:
                    assert other["status"] == "FAILED"
                    assert other["error_message"] == error
                else:
                    assert other["status"] == first_sources["FILE"]["status"] == "READY"
                    assert other["content_hash"] == first_sources["FILE"]["content_hash"]

    asyncio.run(exercise())

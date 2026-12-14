"""PDF ingestion through the authenticated Source API and PostgreSQL worker."""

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


def _pdf(*, with_text=True, padding=0):
    # A standard font with a ToUnicode map simulates the text layer generated
    # by a PDF producer, including non-ASCII text represented by glyph codes.
    cmap = b"""begincmap
1 begincodespacerange
<00> <FF>
endcodespacerange
2 beginbfchar
<41> <09AC09BE098209B209BE>
<42> <D83DDE00>
endbfchar
endcmap"""
    content = (
        b"BT /F1 12 Tf 36 720 Td (" + b"Evidence " + b"A" * 799 + b"B) Tj ET"
        if with_text else b""
    )

    def stream(data):
        return b"<< /Length %d >>\nstream\n" % len(data) + data + b"\nendstream"

    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
        b"/Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /ToUnicode 6 0 R >>",
        stream(content),
        stream(cmap),
    ]
    if padding:
        objects.append(stream(b" " * padding))
    document = bytearray(b"%PDF-1.4\n")
    offsets = []
    for number, obj in enumerate(objects, 1):
        offsets.append(len(document))
        document += b"%d 0 obj\n" % number + obj + b"\nendobj\n"
    xref = len(document)
    document += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1)
    for offset in offsets:
        document += b"%010d 00000 n \n" % offset
    document += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objects) + 1, xref)
    return bytes(document)


@pytest.mark.parametrize("outcome", ["ready", "unreadable", "blank", "different_limits"])
def test_pdf_upload_and_url_ingestion(
    baseline_sessions, disposable_database, monkeypatch, caplog, outcome,
):
    monkeypatch.setenv("SOURCE_INGESTION_ENABLED", "true")
    apply_migrations(disposable_database)
    uri = "https://content.example/document"
    padding = 5 * 1024 * 1024 if outcome == "different_limits" else 0
    document = _pdf(with_text=outcome != "blank", padding=padding)
    if outcome == "unreadable":
        document = b"%PDF-1.4\nsecret malformed document"

    async def resolve(host, port, **_kwargs):
        assert host == "content.example"
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("8.8.8.8", port))]

    def respond(request):
        assert request.headers["host"] == "content.example"
        if request.url.path == "/robots.txt":
            return httpx.Response(404)
        assert request.url.path == "/document"
        return httpx.Response(
            200, headers={"Content-Type": "application/pdf"}, stream=httpx.ByteStream(document),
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
                files = await _study(client, workspace) + "/sources"
                urls = await _study(client, workspace) + "/sources"
                if outcome == "different_limits":
                    too_large = await client.post(files, files={
                        "file": ("evidence.pdf", document + b" " * (5 * 1024 * 1024), "application/pdf"),
                    })
                    assert too_large.status_code == 413
                uploaded = await client.post(files, files={
                    "file": ("evidence.PDF", document, "application/pdf"),
                })
                attached = await client.post(urls, json={"kind": "URL", "uri": uri})
                for response in (uploaded, attached):
                    assert response.status_code == 202
                    assert response.json()["status"] == "PENDING"

                async with sessions.begin() as session:
                    assert await reconcile_pending_source_dispatches(session, queue) == 2
                with psycopg.connect(disposable_database) as conn:
                    assert conn.execute("SELECT count(*) FROM source_chunk").fetchone() == (0,)
                    assert conn.execute("SELECT count(*) FROM source_staged_upload").fetchone() == (1,)
                while await worker.run_once():
                    pass

                digest = f"sha256:{hashlib.sha256(document).hexdigest()}"
                extracted = "Evidence " + "বাংলা" * 799 + "😀"
                errors = {
                    "blank": "Source contains no readable text.",
                    "unreadable": "Source PDF could not be read.",
                }
                file, = (await client.get(files)).json()["items"]
                url, = (await client.get(urls)).json()["items"]
                assert file["title"] == "evidence.PDF"
                assert file["uri"] is None
                assert url["uri"] == uri
                assert file["content_hash"] == digest
                for source in (file, url):
                    error = errors.get(outcome)
                    if source is url and outcome == "different_limits":
                        error = "Source fetch is blocked by policy."
                    with psycopg.connect(disposable_database) as conn:
                        chunk_ids = conn.execute(
                            "SELECT id FROM source_chunk WHERE source_id = %s ORDER BY ordinal",
                            (source["id"],),
                        ).fetchall()
                        assert conn.execute("SELECT count(*) FROM source_staged_upload").fetchone() == (0,)
                        search_hit_count, = conn.execute(
                            "SELECT count(*) FROM source_chunk WHERE source_id = %s "
                            "AND tsv @@ plainto_tsquery('simple', 'Evidence')",
                            (source["id"],),
                        ).fetchone()
                    if error:
                        assert source["status"] == "FAILED"
                        assert source["error_message"] == error
                        assert chunk_ids == []
                        assert search_hit_count == 0
                        continue

                    assert source["status"] == "READY"
                    assert source["content_hash"] == digest
                    assert source["bytes"] == len(document)
                    assert (source["fetched_at"] is not None) == (source is url)
                    assert search_hit_count == 1
                    assert len(chunk_ids) == 2
                    offset = 0
                    for ordinal, (chunk_id,) in enumerate(chunk_ids):
                        response = await client.get(f"/v1/sources/{source['id']}/chunks/{chunk_id}")
                        assert response.status_code == 200
                        chunk = response.json()
                        end = chunk["char_end"]
                        assert (chunk["ordinal"], chunk["char_start"]) == (ordinal, offset)
                        assert 0 < end - offset <= 4000
                        assert chunk["text"] == extracted[offset:end]
                        offset = end
                    assert offset == len(extracted)
                assert "secret malformed document" not in caplog.text

    asyncio.run(exercise())


"""INF-08 backend E2E against a running stack (local compose in CI, or staging).

    E2E_BASE_URL=http://localhost:8000 pytest -c e2e/pytest.ini e2e/api
    E2E_BASE_URL=... E2E_DATABASE_URL=postgresql://... pytest -c e2e/pytest.ini e2e/api   # + FAKE run

What runs today:
  - liveness/readiness of the deployed process (worker running, jobs migrations at head);
  - a FAKE research run end to end through the real queue and worker: enqueue a `research.run`
    job in the stack's Postgres, the stack's worker leases and runs it, the result is PUBLISHED
    with only allowed claim labels.
What waits for other owners (see e2e/README.md): the runs API + SSE (BE-04/05, Pantha) and the
Playwright browser flow (FE-04, Tayeb). Those tests are listed below as skips naming the dependency.
"""

from __future__ import annotations

import asyncio
import os
import time
import uuid

import httpx
import pytest

BASE = os.environ.get("E2E_BASE_URL", "").rstrip("/")
DB = os.environ.get("E2E_DATABASE_URL", "")
WAKE_TIMEOUT_S = float(os.environ.get("E2E_WAKE_TIMEOUT_S", "180"))  # Render free cold start ~90 s
RUN_TIMEOUT_S = float(os.environ.get("E2E_RUN_TIMEOUT_S", "180"))
ALLOWED_LABELS = {"EVIDENCE", "SYNTHETIC", "ASSUMPTION", "REPLAY"}

needs_api = pytest.mark.skipif(not BASE, reason="set E2E_BASE_URL to a running backend")


def get_ready(path: str) -> httpx.Response:
    """Poll until 200 or the wake timeout (scaled-to-zero hosts answer slowly or 502 at first)."""
    deadline, last = time.monotonic() + WAKE_TIMEOUT_S, None
    while time.monotonic() < deadline:
        try:
            last = httpx.get(BASE + path, timeout=30)
            if last.status_code == 200:
                return last
        except httpx.HTTPError:
            pass
        time.sleep(5)
    assert last is not None, f"{BASE}{path} never answered"
    return last


@pytest.mark.api
@needs_api
def test_healthz_reports_running_worker():
    r = get_ready("/healthz")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["status"] == "ok" and body["worker"] in ("running", "disabled")
    assert body["mode"] in ("FAKE", "LIVE", "LOCAL")


@pytest.mark.api
@needs_api
def test_readyz_reports_db_and_migrations():
    r = get_ready("/readyz")
    assert r.status_code == 200, r.text
    checks = r.json()["checks"]
    assert checks["database"]["ok"] and checks["migrations"]["ok"]
    assert checks["migrations"]["version"].startswith("000")


@pytest.mark.api
@pytest.mark.db
@needs_api
@pytest.mark.skipif(not DB, reason="set E2E_DATABASE_URL to the stack's Postgres to enqueue a FAKE run")
def test_fake_run_end_to_end_through_queue_and_worker():
    from psycopg_pool import AsyncConnectionPool

    from bebshax.jobs import DEFAULT_JOB_KIND, JobQueue

    run_id = f"run_E2E{uuid.uuid4().hex[:10]}"

    async def go():
        async with AsyncConnectionPool(DB, min_size=1, max_size=2, open=False) as pool:
            q = JobQueue(pool)
            job = await q.enqueue(
                DEFAULT_JOB_KIND,
                {"mode": "FAKE", "run_id": run_id, "lang": "bn", "workspace_id": "ws_e2e", "auto_approve": True},
            )
            deadline = time.monotonic() + RUN_TIMEOUT_S
            while time.monotonic() < deadline:
                cur = await q.get(job.id)
                if cur and cur.status in ("succeeded", "failed"):
                    return cur
                await asyncio.sleep(1)
            return await q.get(job.id)

    job = asyncio.run(go())
    assert job is not None and job.status == "succeeded", (job.status if job else None, job.last_error if job else None)
    res = job.result
    assert res["run_id"] == run_id and res["mode"] == "FAKE"
    assert res["status"] == "PUBLISHED" and not res["degraded"]
    assert res["events_count"] > 20
    assert {c["type"] for c in res["claims"]} <= ALLOWED_LABELS
    assert res.get("brief", {}).get("sections"), "a published run has a brief"


@pytest.mark.skip(
    reason="walking skeleton via HTTP: POST /v1/studies -> POST /v1/runs -> :approve -> SSE "
    "-> GET brief (08 §6) needs BE-04/BE-05 (Pantha)"
)
def test_walking_skeleton_over_http(): ...


@pytest.mark.skip(
    reason="REPLAY over HTTP: POST /v1/runs/{id}:replay returns mode=REPLAY and the SSE stream "
    "matches the source except mode (INF-09 engine is ready; endpoint is BE-04)"
)
def test_replay_over_http(): ...


@pytest.mark.skip(reason="SSE resume with Last-Event-ID (06 §7) needs BE-05 (Pantha)")
def test_sse_resume(): ...

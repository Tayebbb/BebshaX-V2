"""Exercise Run lifecycle and crash recovery through the authenticated API and PostgreSQL."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from uuid import uuid4

import httpx
import psycopg
import pytest
from alembic import command
from jsonschema import Draft202012Validator
from psycopg_pool import AsyncConnectionPool

from bebshax.domain.runs.fake_publish import PostgresFakePublishGate
from bebshax.jobs import JobQueue, apply_migrations
from bebshax.jobs.reconcile import reconcile_runs
from bebshax.jobs.run_execute import run_execute_job
from bebshax.jobs.run_plan import run_plan_job
from bebshax.jobs.run_replay import run_replay_job

from test_demo_workspace_and_access import _make_token, _test_app

_EVENT_SCHEMA = Path(__file__).resolve().parents[4] / "contracts/events.schema.json"


async def _mutate(client, path, payload=None, *, etag=None):
    headers = {"Idempotency-Key": str(uuid4())}
    if etag:
        headers["If-Match"] = etag
    return await client.post(path, json=payload, headers=headers)


async def _study(client, workspace):
    study = await client.post(
        f"/v1/workspaces/{workspace}/studies",
        json={
            "title": "Office lunch delivery",
            "decision_question": "Which lunch delivery option should we pilot?",
            "persona_pack": "usa",
            "market": {},
            "scenarios": [
                {"label": "Subscription", "description": "Offer weekly lunch delivery"},
                {"label": "Per order", "description": "Offer lunch delivery individually"},
            ],
        },
    )
    assert study.status_code == 201, study.text
    return f"/v1/studies/{study.json()['id']}"


def test_fake_run_resumes_after_publish_rollback_and_replays(
    baseline_sessions,
    disposable_database,
    alembic_config,
    monkeypatch,
):
    apply_migrations(disposable_database)

    async def exercise():
        async with baseline_sessions() as sessions, AsyncConnectionPool(disposable_database) as pool:
            queue = JobQueue(pool)
            app = _test_app(sessions)
            app.state.queue = queue
            auth = {"Authorization": "Bearer " + _make_token(sub="lifecycle", email="lifecycle@example.com")}
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app),
                base_url="http://test",
                headers=auth,
            ) as client:
                workspace = (await client.get("/v1/me")).json()["workspaces"][0]["id"]
                study_url = await _study(client, workspace)
                accepted = await _mutate(client, study_url + "/runs", {"mode": "FAKE", "seed": 42})
                assert accepted.status_code == 202, accepted.text
                run_id = accepted.json()["id"]
                assert accepted.json()["last_seq"] == 1
                url = f"/v1/runs/{run_id}"

                job = await queue.claim(kinds=("run.plan",))
                dispatch = await queue.get_by_idempotency_key(job.idempotency_key)
                with psycopg.connect(disposable_database) as conn:
                    assert conn.execute("SELECT job_id FROM run_dispatch").fetchone() == (dispatch.id,)
                planned = await run_plan_job(job, session_factory=sessions, dsn=disposable_database, queue=queue)
                assert planned["status"] == "AWAITING_APPROVAL"
                assert await queue.complete(job.id, result=planned, attempt=job.attempts)

                paused = await client.get(url)
                plan = paused.json()["plan"]
                plan["hypotheses"][0]["text"] = "<b>Customers prefer the subscription option.</b>"
                approved = await _mutate(
                    client,
                    url + ":approve",
                    {
                        "plan_version": paused.json()["plan_version"],
                        "plan": plan,
                    },
                    etag=paused.headers["ETag"],
                )
                assert approved.status_code == 202, approved.text
                assert approved.json()["plan_version"] == 2
                assert approved.json()["plan"]["hypotheses"][0]["text"] == "Customers prefer the subscription option."

                gate_flush = PostgresFakePublishGate.flush

                async def fail_before_commit(self, session):
                    await gate_flush(self, session)
                    raise RuntimeError("worker interrupted before commit")

                job = await queue.claim(kinds=("run.execute",))
                with monkeypatch.context() as patches:
                    patches.setattr(PostgresFakePublishGate, "flush", fail_before_commit)
                    with pytest.raises(RuntimeError, match="worker interrupted before commit"):
                        await run_execute_job(job, session_factory=sessions, dsn=disposable_database, queue=queue)

                verifying = (await client.get(url)).json()
                assert verifying["status"] == "VERIFYING"
                assert verifying["usage"]["calls"] > paused.json()["usage"]["calls"]
                with psycopg.connect(disposable_database) as conn:
                    assert conn.execute("SELECT count(*) FROM brief").fetchone() == (0,)

                assert await queue.fail(job.id, "interrupted", attempt=job.attempts, base_backoff_s=0) == "queued"
                retry = await queue.claim(kinds=("run.execute",))
                assert retry.id == job.id and retry.attempts == 2
                finished = await run_execute_job(retry, session_factory=sessions, dsn=disposable_database, queue=queue)
                assert finished["status"] == "PUBLISHED"
                assert await queue.complete(retry.id, result=finished, attempt=retry.attempts)

                published = (await client.get(url)).json()
                assert published["usage"] == verifying["usage"]
                response = await client.get(url + "/events")
                events = [json.loads(line[6:]) for line in response.text.splitlines() if line.startswith("data: ")]
                validator = Draft202012Validator(json.loads(_EVENT_SCHEMA.read_text()))
                for seq, event in enumerate(events, 1):
                    validator.validate(event)
                    assert event["id"] == f"{run_id}:{seq}"
                assert events[-1]["type"] == "run.completed"
                assert len(events) == published["last_seq"]
                assert sum(event["type"] == "brief.published" for event in events) == 1
                brief = next(event["payload"]["brief_id"] for event in events if event["type"] == "brief.published")
                with psycopg.connect(disposable_database) as conn:
                    (label,) = conn.execute("SELECT disclaimer FROM brief WHERE id = %s", (brief,)).fetchone()
                    assert label.startswith("FAKE_FIXTURE")

                replay = await _mutate(client, url + ":replay")
                assert replay.status_code == 201, replay.text
                job = await queue.claim(kinds=("run.replay",))
                copy = await run_replay_job(job, session_factory=sessions, queue=queue)
                assert copy["events_copied"] == len(events)
                assert await queue.complete(job.id, result=copy, attempt=job.attempts)

                queued = await _mutate(client, study_url + "/runs", {"mode": "FAKE"})
                assert queued.status_code == 202, queued.text
                job = await queue.claim(kinds=("run.plan",))
                await queue.fail(job.id, "exhausted before handler", attempt=job.attempts, retryable=False)
                assert (await reconcile_runs(sessions, queue))["reconciled"] == 1
                assert (await client.get(f"/v1/runs/{queued.json()['id']}")).json()["status"] == "FAILED_INTERNAL"

    asyncio.run(exercise())
    with psycopg.connect(disposable_database) as conn:
        queue_before = conn.execute("SELECT * FROM jobs ORDER BY id").fetchall()
    command.downgrade(alembic_config, "0005_source_staged_upload")
    command.upgrade(alembic_config, "head")
    with psycopg.connect(disposable_database) as conn:
        assert conn.execute("SELECT * FROM jobs ORDER BY id").fetchall() == queue_before


def test_execution_quota_survives_study_deletion(baseline_sessions):
    async def exercise():
        async with baseline_sessions() as sessions:
            app = _test_app(sessions)
            auth = {"Authorization": "Bearer " + _make_token(sub="quota", email="quota@example.com")}
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app),
                base_url="http://test",
                headers=auth,
            ) as client:
                workspace = (await client.get("/v1/me")).json()["workspaces"][0]["id"]
                for _ in range(5):
                    url = await _study(client, workspace)
                    accepted = await _mutate(client, url + "/runs", {"mode": "FAKE"})
                    assert accepted.status_code == 202
                    cancelled = await _mutate(
                        client,
                        f"/v1/runs/{accepted.json()['id']}:cancel",
                        etag=accepted.headers["ETag"],
                    )
                    assert cancelled.status_code == 202 and cancelled.json()["status"] == "CANCELLED"
                    assert (await client.delete(url, headers={"If-Match": '"1"'})).status_code == 204

                url = await _study(client, workspace)
                limited = await _mutate(client, url + "/runs", {"mode": "FAKE"})
                assert limited.status_code == 429
                assert 0 < int(limited.headers["Retry-After"]) <= 3600

    asyncio.run(exercise())

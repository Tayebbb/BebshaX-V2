"""A LIVE Run end to end through the API and worker, with the Gemini provider replaced by the FAKE model.

It proves the LIVE wiring: real persona pack selection, PostgreSQL evidence search, real statistics,
the simulation disclaimer and the dataset attribution on the published Brief.
"""

from __future__ import annotations

import asyncio

import httpx
import psycopg
from psycopg_pool import AsyncConnectionPool

from bebshax.agents.fake_llm import FakeLLM
from bebshax.jobs import JobQueue, apply_migrations, live_tools
from bebshax.jobs.run_execute import run_execute_job
from bebshax.jobs.run_plan import run_plan_job

from test_demo_workspace_and_access import _make_token, _test_app
from test_run_lifecycle import _mutate, _study

LIVE_ENV = {
    "GEMINI_API_KEY": "test-key",
    "BEBSHAX_GEMINI_REASONING_MODEL": "gemini-test-reasoning",
    "BEBSHAX_GEMINI_FAST_MODEL": "gemini-test-fast",
}


def live_run(sessions, dsn, client_headers, monkeypatch):
    for key, value in LIVE_ENV.items():
        monkeypatch.setenv(key, value)
    monkeypatch.setattr(live_tools, "GeminiProvider", lambda: FakeLLM().provider())
    monkeypatch.setattr(live_tools, "_gateway", None)

    async def exercise():
        async with AsyncConnectionPool(dsn) as pool:
            queue = JobQueue(pool)
            app = _test_app(sessions)
            app.state.queue = queue
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t",
                                         headers=client_headers) as client:
                ws = (await client.get("/v1/me")).json()["workspaces"][0]["id"]
                study_url = await _study(client, ws)
                accepted = await _mutate(client, study_url + "/runs", {"seed": 42})
                assert accepted.status_code == 202, accepted.text
                run = accepted.json()
                assert run["mode"] == "LIVE"
                job = await queue.claim(kinds=("run.plan",))
                planned = await run_plan_job(job, session_factory=sessions, dsn=dsn, queue=queue)
                assert planned["status"] == "AWAITING_APPROVAL", planned
                await queue.complete(job.id, result=planned, attempt=job.attempts)
                paused = await client.get(f"/v1/runs/{run['id']}")
                approved = await _mutate(client, f"/v1/runs/{run['id']}:approve",
                                         {"plan_version": paused.json()["plan_version"], "plan": paused.json()["plan"]},
                                         etag=paused.headers["ETag"])
                assert approved.status_code == 202, approved.text
                job = await queue.claim(kinds=("run.execute",))
                finished = await run_execute_job(job, session_factory=sessions, dsn=dsn, queue=queue)
                await queue.complete(job.id, result=finished, attempt=job.attempts)
                return run["id"], finished, client
    return exercise


def test_live_run_uses_real_personas_and_publishes_a_labelled_brief(baseline_sessions, disposable_database, monkeypatch):
    apply_migrations(disposable_database)
    headers = {"Authorization": "Bearer " + _make_token(sub="live", email="live@example.com")}

    async def go():
        async with baseline_sessions() as sessions:
            run_id, finished, _ = await live_run(sessions, disposable_database, headers, monkeypatch)()
            return run_id, finished

    run_id, finished = asyncio.run(go())
    assert finished["status"] == "PUBLISHED", finished
    with psycopg.connect(disposable_database) as conn:
        disclaimer, attribution = conn.execute(
            "SELECT disclaimer, attribution FROM brief WHERE run_id = %s", (run_id,)).fetchone()
        assert disclaimer.startswith("Simulation — not real customers")
        assert "Nemotron-Personas-USA" in attribution and "CC-BY-4.0" in attribution
        (step,) = conn.execute("SELECT output FROM run_step WHERE run_id = %s AND step_key = 'select_panel'",
                               (run_id,)).fetchone()
        cards = step["update"]["panel"]["cards"]
        assert len(cards) >= 12
        assert all(c["pack_id"] == "usa@2" and c["region_label"] == "United States" for c in cards.values())


def test_results_and_interviews_api(baseline_sessions, disposable_database, monkeypatch, tmp_path):
    import json
    import os

    apply_migrations(disposable_database)
    headers = {"Authorization": "Bearer " + _make_token(sub="reader", email="reader@example.com")}
    stranger = {"Authorization": "Bearer " + _make_token(sub="stranger", email="stranger@example.com")}
    dump = os.environ.get("BEBSHAX_CONTRACT_DUMP")

    async def go():
        async with baseline_sessions() as sessions:
            run_id, finished, _ = await live_run(sessions, disposable_database, headers, monkeypatch)()
            assert finished["status"] == "PUBLISHED"
            app = _test_app(sessions)
            out = {}
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t",
                                         headers=headers) as c:
                base = f"/v1/runs/{run_id}"
                for name, path in (("brief", "/brief"), ("claims", "/claims?limit=100"), ("panel", "/panel?limit=100"),
                                   ("stats", "/panel/stats"), ("responses", "/panel/responses?limit=100")):
                    r = await c.get(base + path)
                    assert r.status_code == 200, (name, r.text)
                    out[name] = r.json()
                md = await c.get(base + "/brief.md")
                assert md.status_code == 200 and "Simulation — not real customers" in md.text
                claim_id = out["claims"]["items"][0]["id"]
                r = await c.get(f"/v1/claims/{claim_id}")
                assert r.status_code == 200, r.text
                out["claim"] = r.json()
                about = await c.get("/v1/about?lang=bn", headers={"Authorization": ""})
                assert about.status_code == 200, about.text
                out["about"] = about.json()
                assert {p["manifest"]["license"] for p in out["about"]["persona_packs"]} == {"CC-BY-4.0"}

                pid = out["panel"]["items"][0]["persona_id"]
                created = await c.post(f"{base}/personas/{pid}/interviews",
                                       json={"probe": "What would make you try this?"})
                assert created.status_code == 201, created.text
                out["interview"] = created.json()
                turn = await c.post(f"/v1/interviews/{out['interview']['id']}/turns", json={"text": "Why?"})
                assert turn.status_code == 200, turn.text
                out["turn"] = turn.json()
                assert out["turn"]["role"] == "PERSONA" and out["turn"]["ordinal"] == 1
                second = await c.post(f"/v1/interviews/{out['interview']['id']}/turns", json={"text": "And price?"})
                assert second.json()["ordinal"] == 2

                assert (await c.get(base + "/brief", headers=stranger)).status_code == 404
                assert (await c.get(f"/v1/claims/{claim_id}", headers=stranger)).status_code == 404
                assert (await c.post(f"/v1/interviews/{out['interview']['id']}/turns", json={"text": "Hi"},
                                     headers=stranger)).status_code == 404
            return out

    out = asyncio.run(go())
    assert out["panel"]["items"][0]["selection_meta"]["manifest_hash"].startswith("sha256:")
    assert out["stats"]["stats"] and out["responses"]["items"]
    assert all(s["text"] for s in out["brief"]["sections"])
    if dump:
        with open(dump, "w", encoding="utf-8") as fh:
            json.dump(out, fh, ensure_ascii=False, indent=1)


def test_new_workspace_gets_sample_studies_when_enabled(baseline_sessions, monkeypatch):
    monkeypatch.setenv("BEBSHAX_SAMPLE_STUDIES", "1")
    headers = {"Authorization": "Bearer " + _make_token(sub="judge", email="judge@example.com")}

    async def go():
        async with baseline_sessions() as sessions:
            app = _test_app(sessions)
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t",
                                         headers=headers) as c:
                ws = (await c.get("/v1/me")).json()["workspaces"][0]["id"]
                await c.get("/v1/me")  # a second visit must not seed again
                r = await c.get(f"/v1/workspaces/{ws}/studies")
                assert r.status_code == 200, r.text
                return r.json()

    body = asyncio.run(go())
    items = body.get("items", body)
    titles = sorted(s["title"] for s in items)
    assert len(titles) == 3 and all(t.startswith("Sample: ") for t in titles)

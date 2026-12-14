"""AX-BE-01 Insights API on real Postgres (+ real Neo4j and a local Delta lakehouse): owners read the genome,
snapshot, history and compare pages; strangers get 404; responses match the OpenAPI schemas; missing stores
degrade to DISABLED / 503 without touching the core API."""
from __future__ import annotations

import asyncio
import contextlib
import os
import sys
from pathlib import Path

import httpx
import pytest
import yaml
from jsonschema import Draft202012Validator
from referencing import Registry, Resource
from referencing.jsonschema import DRAFT202012

from bebshax.jobs import apply_migrations
from test_demo_workspace_and_access import _test_app
from test_evidence_search import _auth, _start_run
from test_run_lifecycle import _mutate, _study

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "unit" / "lakehouse"))
SPEC = yaml.safe_load((Path(__file__).resolve().parents[4] / "contracts/openapi.yaml").read_text(encoding="utf-8"))


_BASE = "file:///contracts/"
_TOOLS = Resource.from_contents(
    __import__("json").loads((Path(__file__).resolve().parents[4] / "contracts/agent/tools.schema.json").read_text(encoding="utf-8")),
    default_specification=DRAFT202012)
_EVENTS = Resource.from_contents(
    __import__("json").loads((Path(__file__).resolve().parents[4] / "contracts/events.schema.json").read_text(encoding="utf-8")),
    default_specification=DRAFT202012)
_REGISTRY = Registry().with_resources([(_BASE + "agent/tools.schema.json", _TOOLS), (_TOOLS.id(), _TOOLS),
                                       (_BASE + "events.schema.json", _EVENTS), (_EVENTS.id(), _EVENTS)])


def schema(name: str) -> Draft202012Validator:
    return Draft202012Validator({"$id": _BASE + "openapi.yaml", "$ref": f"#/components/schemas/{name}",
                                 "components": SPEC["components"]}, registry=_REGISTRY)


async def _setup(sessions, owner: str):
    app = _test_app(sessions)
    client = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test", headers=_auth(owner))
    ws = (await client.get("/v1/me")).json()["workspaces"][0]["id"]
    study = await _study(client, ws)
    first = await _start_run(client, study)
    r = await client.get(f"/v1/runs/{first}")
    cancelled = await _mutate(client, f"/v1/runs/{first}:cancel", etag=r.headers.get("ETag"))
    assert cancelled.status_code == 202, cancelled.text                    # one active run per workspace
    runs = [first, await _start_run(client, study)]
    return app, client, ws, study.rsplit("/", 1)[-1], runs


def test_disabled_stores_degrade_without_breaking_the_api(baseline_sessions, disposable_database, monkeypatch):
    monkeypatch.delenv("NEO4J_URI", raising=False)
    monkeypatch.delenv("BEBSHAX_LAKEHOUSE_ROOT", raising=False)
    apply_migrations(disposable_database)

    async def exercise():
        async with baseline_sessions() as sessions:
            app, client, ws, study, (run, _) = await _setup(sessions, "insights-off")
            async with contextlib.nullcontext():
                g = await client.get(f"/v1/runs/{run}/genome")
                assert g.status_code == 200 and g.json()["projection"]["state"] == "DISABLED"
                assert not list(schema("GenomeGraph").iter_errors(g.json()))
                assert (await client.get(f"/v1/runs/{run}/snapshot")).status_code == 503
                assert (await client.get(f"/v1/studies/{study}/history")).status_code == 503
                assert (await client.get(f"/v1/runs/{run}")).status_code == 200      # core API untouched

    asyncio.run(exercise())


@pytest.mark.skipif(not os.environ.get("NEO4J_URI"), reason="NEO4J_URI is not set")
def test_owner_reads_insights_and_strangers_get_404(baseline_sessions, disposable_database, tmp_path):
    from bebshax.graph.store import GraphStore
    from bebshax.lakehouse.store import Lakehouse
    import importlib.util
    spec = importlib.util.spec_from_file_location(
        "conftest", Path(__file__).resolve().parents[1] / "unit" / "agents" / "conftest.py")
    agents_conftest = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(agents_conftest)
    saved = sys.modules.get("conftest")
    sys.modules["conftest"] = agents_conftest          # lakehouse_runs -> test_real_stats imports `conftest`
    try:
        from lakehouse_runs import finished_run
    finally:
        if saved is not None:
            sys.modules["conftest"] = saved

    apply_migrations(disposable_database)
    graph = GraphStore.from_env()
    graph.ensure_schema()

    async def exercise():
        async with baseline_sessions() as sessions:
            app, client, ws, study, (r1, r2) = await _setup(sessions, "insights-owner")
            lh = Lakehouse(str(tmp_path / "lake"))
            recs = [await asyncio.to_thread(finished_run, run, 7 + i, ws, study) for i, run in enumerate((r1, r2))]
            for rec in recs:
                lh.project_run(rec)
            graph.project_run({**recs[0], "status": "PUBLISHED"})
            app.state.insights_lakehouse, app.state.insights_graph = lh, graph
            async with contextlib.nullcontext():
                g = (await client.get(f"/v1/runs/{r1}/genome", params={"hops": 2})).json()
                assert g["projection"]["state"] == "DONE" and g["nodes"] and len(g["nodes"]) <= 30
                assert not list(schema("GenomeGraph").iter_errors(g))
                assert all(n["synthetic"] for n in g["nodes"] if n["label"] in ("Persona", "Response"))
                pending = (await client.get(f"/v1/runs/{r2}/genome")).json()
                assert pending["projection"]["state"] == "PENDING" and pending["nodes"] == []

                snap = (await client.get(f"/v1/runs/{r1}/snapshot")).json()
                assert not list(schema("ResearchSnapshot").iter_errors(snap)), list(schema("ResearchSnapshot").iter_errors(snap))
                assert snap["synthetic"] is True and snap["stats"]
                hist = (await client.get(f"/v1/studies/{study}/history")).json()
                assert [s["run_id"] for s in hist["snapshots"]] == [r1, r2]
                cmp = await client.get(f"/v1/studies/{study}/compare", params={"left": r1, "right": r2})
                assert cmp.status_code == 200 and not list(schema("ResearchComparison").iter_errors(cmp.json()))
                assert (await client.get(f"/v1/studies/{study}/compare", params={"left": r1})).status_code == 422

            stranger = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test",
                                         headers=_auth("insights-stranger"))
            async with stranger:
                await stranger.get("/v1/me")
                for path in (f"/v1/runs/{r1}/genome", f"/v1/runs/{r1}/snapshot", f"/v1/studies/{study}/history",
                             f"/v1/studies/{study}/compare?left={r1}&right={r2}"):
                    assert (await stranger.get(path)).status_code == 404, path
            graph._run("MATCH (n {workspace_id: $ws}) DETACH DELETE n", ws=ws)

    try:
        asyncio.run(exercise())
    finally:
        graph.close()

"""AX-BE-02 acceptance on a real Neo4j (10 §10): graph populated from an actual run; replay, update and
delete; workspace isolation; bounded traversal. Skips unless NEO4J_URI (and NEO4J_PASSWORD) are set.
"""
from __future__ import annotations

import asyncio
import importlib.util
import os
import uuid
from pathlib import Path

import pytest

pytestmark = pytest.mark.skipif(not os.environ.get("NEO4J_URI"), reason="NEO4J_URI is not set")

AGENTS = Path(__file__).resolve().parents[1] / "unit" / "agents"


def finished_run(run_id: str, seed: int) -> dict:
    """A real FAKE workflow run with the real ML-04/05 tools (the agents test harness, loaded by path)."""
    spec = importlib.util.spec_from_file_location("agents_harness", AGENTS / "conftest.py")
    h_mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(h_mod)
    from bebshax.ml.tools import PanelStatsTools
    h = h_mod.Harness(run_id=run_id)
    fake_registry = h.tools.registry

    def registry():
        reg = fake_registry()
        reg.impls.update(PanelStatsTools(h.store).impls())
        return reg
    h.tools.registry = registry
    h.runner = h.new_runner()
    assert asyncio.run(h.runner.start(h_mod.initial(seed=seed))).status == "AWAITING_APPROVAL"
    assert asyncio.run(h.runner.approve()).status == "PUBLISHED"
    s = h.store
    return {"workspace_id": "ws_A", "study_id": "std_1", "run_id": run_id, "mode": "FAKE", "seed": seed,
            "persona_pack": "bn_in_proxy@fake", "responses": asyncio.run(s.responses(run_id)),
            "claims": asyncio.run(s.claims(run_id))}


@pytest.fixture(scope="module")
def graph():
    from bebshax.graph.store import GraphStore
    g = GraphStore.from_env()
    g.ensure_schema()
    yield g
    g.close()


@pytest.fixture
def ws(graph):
    ids = [f"ws_{uuid.uuid4().hex[:10]}" for _ in range(2)]
    yield ids
    for w in ids:
        graph._run("MATCH (n {workspace_id: $ws}) DETACH DELETE n", ws=w)


@pytest.fixture(scope="module")
def record():
    from bebshax.tools.fakes import DEFAULT_CORPUS
    rec = finished_run("run_G1", 3)
    sources = {}
    for c in DEFAULT_CORPUS:
        sources.setdefault(c["source_id"], {"source_id": c["source_id"], "title": c["source_title"], "chunks": []})
        sources[c["source_id"]]["chunks"].append({"chunk_id": c["chunk_id"]})
    return {**rec, "status": "PUBLISHED", "sources": list(sources.values()),
            "scenarios": [{"id": "scn_A", "label": "A"}, {"id": "scn_B", "label": "B"}]}


def load(graph, rec, w, version=1):
    graph.project_sources(w, rec["sources"])
    graph.project_run({**rec, "workspace_id": w}, version=version)


def snapshot(graph, w):
    return {lb: graph.count(w, lb) for lb in ("Study", "Run", "Scenario", "Persona", "Response", "Claim", "Source", "Chunk")}


def test_actual_run_is_projected_idempotently_with_evidence_only_support(graph, ws, record):
    w = ws[0]
    load(graph, record, w)
    first = snapshot(graph, w)
    published = [c for c in record["claims"] if c["support"] in ("SUPPORTED", "PARTIAL")]
    assert first["Run"] == 1 and first["Claim"] == len(published) and first["Persona"] > 0
    expected = sorted((c["id"], x["target_id"]) for c in published if c["type"] == "EVIDENCE"
                      for x in c["citations"] if x["target_kind"] == "CHUNK")
    assert graph.edges_of(w, "SUPPORTED_BY") == expected and expected
    load(graph, record, w)                                   # replayed projection
    assert snapshot(graph, w) == first
    assert graph.edges_of(w, "SUPPORTED_BY") == expected


def test_update_reconciles_and_delete_policies_hold(graph, ws, record):
    w = ws[0]
    load(graph, record, w)
    dropped = next(c for c in record["claims"] if c["support"] == "SUPPORTED")
    load(graph, {**record, "claims": [c for c in record["claims"] if c is not dropped]}, w, version=2)
    assert all(a != dropped["id"] for a, _ in graph.edges_of(w, "SUPPORTED_BY") + graph.edges_of(w, "DERIVED_FROM"))
    assert graph.count(w, "Claim") == sum(c["support"] in ("SUPPORTED", "PARTIAL") for c in record["claims"]) - 1

    graph.purge_run(w, "run_G1")
    after = snapshot(graph, w)
    assert after["Run"] == after["Claim"] == after["Response"] == after["Persona"] == 0
    assert after["Study"] == 1 and after["Chunk"] == 3       # the study and its sources outlive the run
    graph.purge_source(w, record["sources"][0]["source_id"])
    assert graph.count(w, "Chunk") == 3 - len(record["sources"][0]["chunks"])


def test_workspaces_are_isolated_and_traversal_is_bounded(graph, ws, record):
    a, b = ws
    load(graph, record, a)
    assert graph.neighbors(b, "Run", "run_G1") == {"nodes": []}
    assert graph.neighbors(b, "Chunk", "chk_F001", hops=2) == {"nodes": []}
    near = graph.neighbors(a, "Run", "run_G1", hops=5, limit=500)
    assert 0 < len(near["nodes"]) <= 30
    load(graph, record, b)
    assert graph.count(a, "Run") == graph.count(b, "Run") == 1   # same canonical ids, separate workspaces

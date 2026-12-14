"""AX-BE-03 fusion and fallback rules, without a database (the real Neo4j + Postgres path is an integration test)."""
from __future__ import annotations

import asyncio
from types import SimpleNamespace

from bebshax.graph.retrieval import MAX_CANDIDATES, GraphAssistedSearch, fuse

SCOPE = SimpleNamespace(workspace_id="ws_A", run_id="run_1")


def hit(cid, src="src_1"):
    return {"chunk_id": cid, "source_id": src, "source_title": "T", "text": f"text {cid}", "char_start": 0,
            "char_end": 5, "score": 0.1}


async def base(args, scope):
    return {"hits": [hit("chk_A"), hit("chk_B")]}


async def resolve(scope, ids):
    return {i: hit(i, "src_2") for i in ids if i != "chk_FOREIGN"}   # Postgres eligibility drops foreign ids


class Graph:
    def __init__(self, records=None, fail=False):
        self.records, self.fail, self.calls = records or [], fail, []

    def _run(self, cypher, **params):
        self.calls.append(params)
        if self.fail:
            raise ConnectionError("neo4j down")
        return self.records


def run(search, **args):
    return asyncio.run(search({"query": "lunch price", "k": 8, **args}, SCOPE))


def test_disabled_and_unavailable_graph_fall_back_to_the_baseline():
    assert run(GraphAssistedSearch(base, resolve, None))["retrieval"] == {"graph": "DISABLED", "search_hits": 2}
    out = run(GraphAssistedSearch(base, resolve, Graph(fail=True)))
    assert out["retrieval"]["graph"] == "UNAVAILABLE" and [h["chunk_id"] for h in out["hits"]] == ["chk_A", "chk_B"]


def test_graph_candidates_are_resolved_scoped_fused_and_deduplicated():
    g = Graph([{"chunk_id": "chk_B", "via": ["SUPPORTED_BY", "SUPPORTED_BY"]},
               {"chunk_id": "chk_C", "via": ["BELONGS_TO", "BELONGS_TO"]},
               {"chunk_id": "chk_FOREIGN", "via": ["BELONGS_TO", "BELONGS_TO"]}])
    out = run(GraphAssistedSearch(base, resolve, g, base_method=lambda: "HYBRID"))
    by = {h["chunk_id"]: h for h in out["hits"]}
    assert set(by) == {"chk_A", "chk_B", "chk_C"}                       # foreign id never reaches the LLM
    assert by["chk_B"]["method"] == "FUSED" and by["chk_A"]["method"] == "HYBRID" and by["chk_C"]["method"] == "GRAPH"
    assert by["chk_C"]["text"] == "text chk_C" and by["chk_C"]["source_id"] == "src_2"   # text from Postgres
    assert out["hits"][0]["chunk_id"] == "chk_B"                          # found twice ranks first
    assert out["retrieval"] == {"graph": "USED", "search_hits": 2, "graph_candidates": 2}
    assert g.calls[0]["ws"] == "ws_A" and g.calls[0]["limit"] == MAX_CANDIDATES


def test_fusion_is_deterministic_and_respects_k():
    hits = [hit(f"chk_{i}") for i in range(5)]
    cands = [{"chunk_id": f"chk_G{i}", "via": ["BELONGS_TO", "BELONGS_TO"]} for i in range(5)]
    rows = {c["chunk_id"]: hit(c["chunk_id"]) for c in cands}
    a = fuse(hits, cands, rows, "LEXICAL", 4)
    assert a == fuse(hits, cands, rows, "LEXICAL", 4) and len(a) == 4

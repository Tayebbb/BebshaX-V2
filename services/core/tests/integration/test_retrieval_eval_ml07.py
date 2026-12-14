"""ML-07 retrieval evaluation: full-text vs hybrid vs graph-assisted, on the BE-06 hand-labelled set.

Runs every arm through the production search code on real Postgres (and Neo4j for the graph arms).
Embeddings are the BE-06 controlled trigram provider: no LIVE embedding route is verified, so hybrid numbers
are `controlled`, not a quality-gate result. Two graph arms:
- `*_graph`: the graph holds what a fresh workspace would really have (sources and their chunks), no labels;
- `hybrid_graph_oracle`: a prior published claim co-cites each labelled pair. It uses the labels, so it is a
  mechanism check (what co-citation *can* add), never a quality result.
Set ML07_REPORT=<path.json> to write the report. Needs DATABASE_URL and NEO4J_URI.
"""
from __future__ import annotations

import asyncio
import json
import os
import random
import time
import uuid
from statistics import mean

import pytest

from bebshax.domain.sources.search import PostgresEvidenceSearch, graph_assisted
from bebshax.llm import Budget, Mode, RunContext
from evidence_recall import load_dataset
from test_evidence_recall import benchmark_corpus, controlled_embeddings  # noqa: F401  (fixture)

pytestmark = pytest.mark.skipif(not os.environ.get("NEO4J_URI"), reason="NEO4J_URI is not set")
K, B, SEED = 8, 2000, 7


def paired_ci(a: list[float], b: list[float]) -> dict:
    """Percentile bootstrap over queries of mean(b - a); deterministic seed."""
    d = [y - x for x, y in zip(a, b)]
    rng = random.Random(SEED)
    boots = sorted(mean(rng.choice(d) for _ in d) for _ in range(B))
    return {"delta": round(mean(d), 4), "ci95": [round(boots[int(0.025 * B)], 4), round(boots[int(0.975 * B) - 1], 4)]}


def _graph_evaluate(graph):
    async def evaluate(sessions, scope, embeddings, labels_by_chunk, *, verification):
        corpus, queries, fingerprint = load_dataset()
        chunk_by_label = {v: k for k, v in labels_by_chunk.items()}
        ws = scope.workspace_id
        graph.project_sources(ws, [{"source_id": f"src_{lbl}", "chunks": [{"chunk_id": cid}]}
                                   for cid, lbl in labels_by_chunk.items()])
        ctx = RunContext(scope.run_id, Mode.LIVE, Budget(max_calls=400, max_tokens=10**7))

        def fts():
            return PostgresEvidenceSearch(sessions)

        def hyb():
            return PostgresEvidenceSearch(sessions, embeddings=embeddings, run_context=ctx)

        arms = {"full_text": fts(), "hybrid": hyb(),
                "full_text_graph": graph_assisted(fts(), graph), "hybrid_graph": graph_assisted(hyb(), graph)}
        rows = []
        for q in queries:
            row = {"id": q["id"], "language": q["language"], "relevant": q["relevant"]}
            for name, search in arms.items():
                t = time.perf_counter()
                out = await search({"query": q["query"], "k": K}, scope)
                ms = (time.perf_counter() - t) * 1000
                hits = [labels_by_chunk[h["chunk_id"]] for h in out["hits"]]
                assert len(hits) == len(set(hits)) <= K
                row[name] = {"hits": hits, "ms": round(ms, 1), "graph": out.get("retrieval", {}).get("graph"),
                             "recall_at_8": len(set(hits) & set(q["relevant"])) / len(q["relevant"])}
            rows.append(row)

        # Oracle diagnostic: one prior published claim per labelled pair (uses the labels).
        pairs = {tuple(sorted(q["relevant"])) for q in queries}
        graph.project_run({"workspace_id": ws, "study_id": "std_oracle", "run_id": f"run_O{uuid.uuid4().hex[:6]}",
                           "mode": "FAKE", "status": "PUBLISHED", "responses": [],
                           "claims": [{"id": f"clm_O{i}", "type": "EVIDENCE", "support": "SUPPORTED",
                                       "citations": [{"target_kind": "CHUNK", "target_id": chunk_by_label[x]} for x in p]}
                                      for i, p in enumerate(sorted(pairs))]})
        oracle = graph_assisted(hyb(), graph)
        for q, row in zip(queries, rows):
            out = await oracle({"query": q["query"], "k": K}, scope)
            hits = [labels_by_chunk[h["chunk_id"]] for h in out["hits"]]
            row["hybrid_graph_oracle"] = {"hits": hits,
                                          "recall_at_8": len(set(hits) & set(q["relevant"])) / len(q["relevant"])}
        graph._run("MATCH (n {workspace_id: $ws}) DETACH DELETE n", ws=ws)

        names = [*arms, "hybrid_graph_oracle"]
        recall = {n: [r[n]["recall_at_8"] for r in rows] for n in names}
        by_lang = {lang: {n: round(mean(r[n]["recall_at_8"] for r in rows if r["language"] == lang), 4) for n in names}
                   for lang in ("en", "bn")}
        lat = {n: {"median_ms": sorted(r[n]["ms"] for r in rows)[len(rows) // 2],
                   "max_ms": max(r[n]["ms"] for r in rows)} for n in arms}
        return {
            "task": "ML-07", "eligibility": "controlled", "labels": "BE-06 hand-labelled set (20 queries, 10 en / 10 bn)",
            "dataset_sha256": fingerprint, "k": K, "bootstrap": {"B": B, "seed": SEED},
            "mean_recall_at_8": {n: round(mean(v), 4) for n, v in recall.items()}, "by_language": by_lang,
            "paired": {"hybrid_vs_full_text": paired_ci(recall["full_text"], recall["hybrid"]),
                       "full_text_graph_vs_full_text": paired_ci(recall["full_text"], recall["full_text_graph"]),
                       "hybrid_graph_vs_hybrid": paired_ci(recall["hybrid"], recall["hybrid_graph"]),
                       "oracle_vs_hybrid (diagnostic only)": paired_ci(recall["hybrid"], recall["hybrid_graph_oracle"])},
            "latency": lat,
            "graph_status": {n: sorted({r[n]["graph"] for r in rows if r[n]["graph"]}) for n in arms},
            "queries": rows,
        }
    return evaluate


def test_ml07_retrieval_comparison(benchmark_corpus):  # noqa: F811
    from bebshax.graph.store import GraphStore
    graph = GraphStore.from_env()
    graph.ensure_schema()
    try:
        report = asyncio.run(benchmark_corpus(_graph_evaluate(graph), controlled_embeddings(), verification=None))
    finally:
        graph.close()
    assert len(report["queries"]) == 20
    # A graph that only knows source membership cannot change single-chunk sources: graph arms equal their bases.
    assert report["mean_recall_at_8"]["hybrid_graph"] == report["mean_recall_at_8"]["hybrid"]
    if os.environ.get("ML07_REPORT"):
        with open(os.environ["ML07_REPORT"], "w", encoding="utf-8") as f:
            json.dump(report, f, ensure_ascii=False, indent=2)
    print(json.dumps({k: report[k] for k in ("mean_recall_at_8", "paired", "latency", "graph_status")}, indent=2))

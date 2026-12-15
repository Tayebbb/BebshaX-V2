"""Graph-assisted evidence retrieval (AX-BE-03 / AX-AI-02, 10 §3.3).

Wraps the existing search_evidence tool (BE-06 full-text or hybrid). For one call:
1. run the baseline search;
2. walk the workspace's Customer Genome graph from the baseline hits (≤ 8 seeds, ≤ 2 hops, ≤ 30 candidates),
   only along BELONGS_TO (chunks of the same source) and SUPPORTED_BY (chunks co-cited by a published
   evidence claim), and only to Chunk nodes — personas and synthetic responses are never evidence;
3. resolve every graph candidate through Postgres with the run's normal eligibility (pinned, READY, retained,
   same workspace), so text always comes from the authoritative store and stale graph data cannot leak;
4. fuse the two rankings with deterministic RRF, deduplicate by chunk id, and mark each hit's method
   (LEXICAL/HYBRID, GRAPH or FUSED) and graph path.
If the graph is disabled or fails, the baseline result is returned unchanged apart from `retrieval.graph`.
The Evidence Analyst's search limit and replanning rules live in the node and are not touched here.
"""
from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass

RRF_K = 60.0
MAX_SEEDS, MAX_CANDIDATES = 8, 30

# 2-hop walks that end on a Chunk of the same workspace. Weights order candidate kinds; ties break on id.
_WALK = """
UNWIND $seeds AS seed
MATCH (s:Chunk {workspace_id: $ws, id: seed})
CALL {
  WITH s
  MATCH (s)-[:BELONGS_TO]->(src:Source {workspace_id: $ws})<-[:BELONGS_TO]-(c:Chunk {workspace_id: $ws})
  RETURN c, ['BELONGS_TO', 'BELONGS_TO'] AS via, 1 AS weight
  UNION
  WITH s
  MATCH (s)<-[:SUPPORTED_BY]-(cl:Claim {workspace_id: $ws, published: true})-[:SUPPORTED_BY]->(c:Chunk {workspace_id: $ws})
  RETURN c, ['SUPPORTED_BY', 'SUPPORTED_BY'] AS via, 2 AS weight
}
WITH c, via, weight, seed WHERE NOT c.id IN $seeds
RETURN c.id AS chunk_id, collect(DISTINCT seed) AS seeds, max(weight) AS weight, head(collect(via)) AS via
ORDER BY weight DESC, size(seeds) DESC, chunk_id
LIMIT $limit
"""

Search = Callable[[dict, object], Awaitable[dict]]
Resolve = Callable[[object, list[str]], Awaitable[dict[str, dict]]]


@dataclass
class GraphAssistedSearch:
    base: Search                        # the existing search_evidence implementation
    resolve: Resolve                    # (scope, chunk_ids) -> {chunk_id: row} via Postgres eligibility
    graph: object | None = None         # graph.store.GraphStore, or None when NEO4J_URI is unset
    base_method: Callable[[], str] = lambda: "LEXICAL"

    def candidates(self, workspace_id: str, seeds: list[str]) -> list[dict]:
        recs = self.graph._run(_WALK, ws=workspace_id, seeds=seeds[:MAX_SEEDS], limit=MAX_CANDIDATES)
        return [{"chunk_id": r["chunk_id"], "via": list(r["via"])} for r in recs]

    async def __call__(self, args: dict, scope) -> dict:
        out = await self.base(args, scope)
        hits = out["hits"]
        if self.graph is None:
            return {"hits": hits, "retrieval": {"graph": "DISABLED", "search_hits": len(hits)}}
        if not hits:
            return {"hits": hits, "retrieval": {"graph": "NO_CANDIDATES", "search_hits": 0, "graph_candidates": 0}}
        try:
            cands = self.candidates(scope.workspace_id, [h["chunk_id"] for h in hits])
        except Exception:   # Neo4j down or misconfigured: fall back to the baseline, never fail the run
            return {"hits": hits, "retrieval": {"graph": "UNAVAILABLE", "search_hits": len(hits)}}
        rows = await self.resolve(scope, [c["chunk_id"] for c in cands]) if cands else {}
        cands = [c for c in cands if c["chunk_id"] in rows]   # unauthorised, purged or stale ids drop out here
        fused = fuse(hits, cands, rows, self.base_method(), args.get("k", 8))
        return {"hits": fused, "retrieval": {"graph": "USED" if cands else "NO_CANDIDATES",
                                             "search_hits": len(hits), "graph_candidates": len(cands)}}


def fuse(hits: list[dict], cands: list[dict], rows: dict[str, dict], base_method: str, k: int) -> list[dict]:
    """Deterministic reciprocal-rank fusion over the search list and the graph list, deduplicated by chunk id."""
    score: dict[str, float] = {}
    entry: dict[str, dict] = {}
    for rank, h in enumerate(hits, start=1):
        score[h["chunk_id"]] = score.get(h["chunk_id"], 0.0) + 1.0 / (RRF_K + rank)
        entry[h["chunk_id"]] = {**h, "method": base_method}
    for rank, c in enumerate(cands, start=1):
        cid = c["chunk_id"]
        score[cid] = score.get(cid, 0.0) + 1.0 / (RRF_K + rank)
        if cid in entry:
            entry[cid] = {**entry[cid], "method": "FUSED", "via": c["via"]}
        else:
            r = rows[cid]
            entry[cid] = {"chunk_id": cid, "source_id": r["source_id"], "source_title": r.get("source_title"),
                          "text": r["text"], "char_start": r["char_start"], "char_end": r["char_end"],
                          "method": "GRAPH", "via": c["via"]}
    order = sorted(score, key=lambda cid: (-score[cid], cid))[:k]
    out = []
    for cid in order:
        e = {key: v for key, v in entry[cid].items() if v is not None or key != "source_title"}
        e["score"] = round(score[cid], 6)
        out.append(e)
    return out

"""Neo4j repository for the Customer Genome graph (AX-BE-02).

- Feature-flagged: `GraphStore.from_env()` returns None unless NEO4J_URI is set; callers then skip the graph
  and the core run is unaffected (10 §2).
- Idempotent: nodes MERGE on (workspace_id, id) per label, with a composite uniqueness constraint; edges
  MERGE between those nodes. Re-projecting a run with a new `version` removes the run's nodes the new
  version no longer has (and their edges), so updates reconcile and leave no orphans.
- Every query is parameterised and filtered by workspace_id. Labels and edge types are interpolated only
  after checking them against the fixed lists in `model`.
"""
from __future__ import annotations

import os
from dataclasses import dataclass

from neo4j import Driver, GraphDatabase

from .model import EDGES, LABELS, RUN_SCOPED, run_graph, source_graph

MAX_HOPS, MAX_NODES = 2, 30
RUN_OWNED = (*RUN_SCOPED, "Run")


def _label(x: str) -> str:
    if x not in LABELS:
        raise ValueError(f"unknown label {x!r}")
    return x


def _edge(x: str) -> str:
    if x not in EDGES:
        raise ValueError(f"unknown edge type {x!r}")
    return x


@dataclass
class GraphStore:
    driver: Driver
    database: str = "neo4j"

    @classmethod
    def from_env(cls) -> GraphStore | None:
        uri = os.environ.get("NEO4J_URI", "").strip()
        if not uri:
            return None
        auth = (os.environ.get("NEO4J_USER", "neo4j"), os.environ["NEO4J_PASSWORD"])
        return cls(GraphDatabase.driver(uri, auth=auth))

    def close(self) -> None:
        self.driver.close()

    def _run(self, cypher: str, **params):
        return self.driver.execute_query(cypher, params, database_=self.database).records

    def ensure_schema(self) -> None:
        for label in LABELS:
            self._run(f"CREATE CONSTRAINT {label.lower()}_key IF NOT EXISTS FOR (n:{label}) "
                      f"REQUIRE (n.workspace_id, n.id) IS UNIQUE")
            self._run(f"CREATE INDEX {label.lower()}_run IF NOT EXISTS FOR (n:{label}) ON (n.run_id)")

    def _write(self, workspace_id: str, nodes: list[dict], edges: list[dict], run_id: str | None, version: int) -> None:
        by_label: dict[str, list[dict]] = {}
        for n in nodes:
            by_label.setdefault(_label(n["label"]), []).append({"id": n["id"], "props": n["props"]})
        for label, rows in by_label.items():
            owned = run_id if label in RUN_OWNED else None   # Study, Source and Chunk outlive any one run
            self._run(f"UNWIND $rows AS r MERGE (n:{label} {{workspace_id: $ws, id: r.id}}) "
                      "SET n += r.props, n.run_id = coalesce($run, n.run_id), n.version = $version",
                      rows=rows, ws=workspace_id, run=owned, version=version)
        groups: dict[tuple[str, str, str], list[dict]] = {}
        for e in edges:
            key = (_edge(e["type"]), _label(e["from"][0]), _label(e["to"][0]))
            groups.setdefault(key, []).append({"a": e["from"][1], "b": e["to"][1]})
        for (kind, la, lb), rows in groups.items():
            self._run(f"UNWIND $rows AS r MATCH (a:{la} {{workspace_id: $ws, id: r.a}}) "
                      f"MATCH (b:{lb} {{workspace_id: $ws, id: r.b}}) MERGE (a)-[x:{kind}]->(b) SET x.version = $version",
                      rows=rows, ws=workspace_id, version=version)

    def project_sources(self, workspace_id: str, sources: list[dict], version: int = 1) -> None:
        nodes, edges = source_graph(sources)
        self._write(workspace_id, nodes, edges, None, version)

    def project_run(self, rec: dict, version: int = 1) -> None:
        nodes, edges = run_graph(rec)
        ws, rid = rec["workspace_id"], rec["run_id"]
        self._write(ws, nodes, edges, rid, version)
        # reconcile: drop run-owned nodes and edges the new version no longer has
        self._run("MATCH (n {workspace_id: $ws, run_id: $run}) WHERE n.version <> $version AND any(l IN labels(n) WHERE l IN $scoped) "
                  "DETACH DELETE n", ws=ws, run=rid, version=version, scoped=list(RUN_SCOPED))
        self._run("MATCH (a {workspace_id: $ws, run_id: $run})-[x]->() WHERE x.version <> $version DELETE x",
                  ws=ws, run=rid, version=version)

    def purge_run(self, workspace_id: str, run_id: str) -> None:
        self._run("MATCH (n {workspace_id: $ws, run_id: $run}) DETACH DELETE n", ws=workspace_id, run=run_id)

    def purge_source(self, workspace_id: str, source_id: str) -> None:
        self._run("MATCH (s:Source {workspace_id: $ws, id: $sid}) OPTIONAL MATCH (c:Chunk {workspace_id: $ws})-[:BELONGS_TO]->(s) "
                  "DETACH DELETE c, s", ws=workspace_id, sid=source_id)

    def neighbors(self, workspace_id: str, label: str, node_id: str, hops: int = 1, limit: int = MAX_NODES) -> dict:
        """Bounded neighbourhood (≤ 2 hops, ≤ 30 nodes) inside one workspace. Unknown or foreign → empty."""
        hops, limit = max(1, min(hops, MAX_HOPS)), max(1, min(limit, MAX_NODES))
        recs = self._run(f"MATCH (s:{_label(label)} {{workspace_id: $ws, id: $id}}) "
                         f"MATCH p = (s)-[*1..{hops}]-(m) WHERE all(x IN nodes(p) WHERE x.workspace_id = $ws) "
                         "WITH DISTINCT m, relationships(p) AS rels LIMIT $limit "
                         "RETURN labels(m)[0] AS label, m.id AS id, [r IN rels | type(r)] AS via",
                         ws=workspace_id, id=node_id, limit=limit)
        return {"nodes": [{"label": r["label"], "id": r["id"], "via": r["via"]} for r in recs]}

    def count(self, workspace_id: str, label: str) -> int:
        return self._run(f"MATCH (n:{_label(label)} {{workspace_id: $ws}}) RETURN count(n) AS c", ws=workspace_id)[0]["c"]

    def edges_of(self, workspace_id: str, kind: str) -> list[tuple[str, str]]:
        recs = self._run(f"MATCH (a {{workspace_id: $ws}})-[:{_edge(kind)}]->(b) RETURN a.id AS a, b.id AS b ORDER BY a, b",
                         ws=workspace_id)
        return [(r["a"], r["b"]) for r in recs]

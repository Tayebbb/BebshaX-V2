"""Customer Genome MCP tools (AX-AI-03): bounded, workspace-scoped reads of the Neo4j graph (AX-BE-02).

- get_genome_neighbors: GraphStore.neighbors (≤ 2 hops, ≤ 30 nodes) inside the authorized Run's workspace.
- get_segment_hypotheses: the Run's synthetic panel segment and its hypotheses, through one fixed query.
The caller picks a start label from a fixed list and an id; nothing else reaches Cypher. Every node is
filtered by the workspace that the Run resolved to, so another workspace's ids simply find nothing.
"""
from __future__ import annotations

from typing import Annotated, Literal

from mcp.server.mcpserver import Context, MCPServer
from pydantic import Field

from .scope import READ_ONLY, Backend, McpToolError, _scope, off_thread, require

TOOL_NAMES = ("get_genome_neighbors", "get_segment_hypotheses")
GRAPH = "Customer Genome graph"
StartLabel = Literal["Run", "Study", "Scenario", "Segment", "Persona", "Response", "Hypothesis", "Claim",
                     "Source", "Chunk", "ValidationTest"]
RunId = Annotated[str, Field(min_length=1, max_length=64)]

SEGMENT_QUERY = (
    "MATCH (r:Run {workspace_id: $ws, id: $run}) "
    "OPTIONAL MATCH (s:Segment {workspace_id: $ws, id: $segment}) "
    "OPTIONAL MATCH (p:Persona {workspace_id: $ws})-[:BELONGS_TO]->(s) "
    "WITH r, s, count(DISTINCT p) AS personas "
    "OPTIONAL MATCH (h:Hypothesis {workspace_id: $ws, run_id: $run}) "
    "WITH r, s, personas, h ORDER BY h.id "
    "RETURN s.id AS segment_id, s.persona_pack AS persona_pack, s.region_label AS region_label, "
    "personas, [x IN collect(h) | {id: x.id, text: x.text, status: x.status}][..$limit] AS hypotheses"
)


def segment_hypotheses(graph, workspace_id: str, run_id: str, limit: int) -> dict:
    records = graph.driver.execute_query(
        SEGMENT_QUERY, {"ws": workspace_id, "run": run_id, "segment": f"{run_id}:panel", "limit": limit},
        database_=graph.database).records
    if not records:   # the run has not been projected (yet): authorized, but nothing to show
        return {"run_id": run_id, "projected": False, "segment": None, "hypotheses": []}
    row = records[0]
    prefix = f"{run_id}:"
    segment = None if row["segment_id"] is None else {
        "id": row["segment_id"], "persona_pack": row["persona_pack"], "region_label": row["region_label"],
        "persona_count": row["personas"], "synthetic": True}
    hypotheses = [{"id": h["id"].removeprefix(prefix), "text": h["text"], "status": h["status"] or "UNVALIDATED"}
                  for h in row["hypotheses"]]
    return {"run_id": run_id, "projected": True, "segment": segment, "hypotheses": hypotheses}


def register(server: MCPServer, backend: Backend) -> None:
    @server.tool(annotations=READ_ONLY, description=(
        "Walk the Customer Genome graph around a node of one of your research runs: at most 2 hops and 30 "
        "nodes, inside the run's workspace. Start defaults to the Run itself. Personas, segments and "
        "responses are SYNTHETIC simulations, not real customers. Withheld claims are never in the graph."))
    async def get_genome_neighbors(run_id: RunId, start_label: StartLabel = "Run",
                                   start_id: Annotated[str | None, Field(max_length=160)] = None,
                                   hops: Annotated[int, Field(ge=1, le=2)] = 1,
                                   limit: Annotated[int, Field(ge=1, le=30)] = 30,
                                   ctx: Context = None) -> dict:  # type: ignore[assignment]
        scope = await _scope(backend, ctx, run_id)
        graph = require(backend.graph, "get_genome_neighbors", GRAPH)
        node_id = start_id or (run_id if start_label == "Run" else "")
        if not node_id:
            raise McpToolError("start_id is required unless start_label is Run.")
        result = await off_thread("get_genome_neighbors", graph.neighbors, scope.workspace_id, start_label,
                                  node_id, hops, limit)
        return {"run_id": run_id, "start": {"label": start_label, "id": node_id}, "hops": hops,
                "nodes": result["nodes"], "synthetic_note": "Persona, Segment and Response nodes are simulations."}

    @server.tool(annotations=READ_ONLY, description=(
        "Get the synthetic panel segment of one of your research runs (persona pack, proxy region, persona "
        "count) and the hypotheses projected for it. Hypotheses are UNVALIDATED until tested with real people; "
        "the list is empty when the run recorded none."))
    async def get_segment_hypotheses(run_id: RunId, limit: Annotated[int, Field(ge=1, le=50)] = 20,
                                     ctx: Context = None) -> dict:  # type: ignore[assignment]
        scope = await _scope(backend, ctx, run_id)
        graph = require(backend.graph, "get_segment_hypotheses", GRAPH)
        return await off_thread("get_segment_hypotheses", segment_hypotheses, graph, scope.workspace_id,
                                run_id, limit)


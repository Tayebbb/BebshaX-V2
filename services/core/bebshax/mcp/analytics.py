"""Research analytics MCP tools (AX-AI-03): pinned lakehouse snapshots read through DuckDB (AX-BE-04).

- get_research_snapshot: one Run's results exactly as projected (stats, robustness verdicts, summary).
- compare_studies: two Runs of one Study compared statistic by statistic, plus the Study's run history.
Reads go through bebshax.lakehouse.reads (fixed, parameterised queries, always filtered by workspace). The
workspace comes from the API's authorization of the Run or Study; ids outside it are "Not found.".
"""
from __future__ import annotations

from typing import Annotated, Any

from mcp.server.mcpserver import Context, MCPServer
from pydantic import Field

from .scope import NOT_FOUND, READ_ONLY, Backend, McpToolError, _scope, off_thread, require, study_scope

TOOL_NAMES = ("get_research_snapshot", "compare_studies")
LAKEHOUSE = "research lakehouse"
Id = Annotated[str, Field(min_length=1, max_length=64)]
SYNTHETIC_NOTE = ("Statistics describe a SYNTHETIC persona panel (a simulation with proxy demographics), "
                  "not a measured population.")


def _reads():
    from bebshax.lakehouse import reads   # duckdb/deltalake load only when the lakehouse is used
    return reads


def _snapshot(lakehouse, workspace_id: str, run_id: str, max_stats: int) -> dict[str, Any]:
    reads = _reads()
    try:
        snap = reads.snapshot(lakehouse, workspace_id, run_id)
    except reads.NotFound:   # not projected yet, or purged
        raise McpToolError(NOT_FOUND) from None
    stats = snap["stats"]
    return {**snap, "stats": stats[:max_stats], "stats_total": len(stats), "truncated": len(stats) > max_stats,
            "note": SYNTHETIC_NOTE}


def _compare(lakehouse, workspace_id: str, study_id: str, left: str, right: str, max_stats: int) -> dict[str, Any]:
    reads = _reads()
    try:
        out = reads.compare(lakehouse, workspace_id, left, right)
        history = reads.history(lakehouse, workspace_id, study_id)
    except (reads.NotFound, ValueError):   # unprojected run, or (after authorization, never) two studies
        raise McpToolError(NOT_FOUND) from None
    if out["study_id"] != study_id:
        raise McpToolError(NOT_FOUND)
    stats = out["stats"]
    return {**out, "stats": stats[:max_stats], "stats_total": len(stats), "truncated": len(stats) > max_stats,
            "history": history[-50:], "note": SYNTHETIC_NOTE}


def register(server: MCPServer, backend: Backend) -> None:
    @server.tool(annotations=READ_ONLY, description=(
        "Get the pinned research snapshot of one of your runs: per-question statistics (with n and intervals), "
        "robustness verdicts, seed, mode and cost summary, exactly as recorded when the run finished. "
        "Figures come from a synthetic persona panel, not real respondents."))
    async def get_research_snapshot(run_id: Id, max_stats: Annotated[int, Field(ge=1, le=500)] = 200,
                                    ctx: Context = None) -> dict:  # type: ignore[assignment]
        scope = await _scope(backend, ctx, run_id)
        lakehouse = require(backend.lakehouse, "get_research_snapshot", LAKEHOUSE)
        return await off_thread("get_research_snapshot", _snapshot, lakehouse, scope.workspace_id, run_id,
                                max_stats)

    @server.tool(annotations=READ_ONLY, description=(
        "Compare two runs of one of your studies statistic by statistic (left vs right mean, n and change), "
        "with each run's seed and mode and the study's snapshot history. Both runs must belong to the study. "
        "Figures come from synthetic persona panels, not real respondents."))
    async def compare_studies(study_id: Id, left_run_id: Id, right_run_id: Id,
                              max_stats: Annotated[int, Field(ge=1, le=500)] = 200,
                              ctx: Context = None) -> dict:  # type: ignore[assignment]
        workspace_id = await study_scope(backend, ctx, study_id, (left_run_id, right_run_id))
        lakehouse = require(backend.lakehouse, "compare_studies", LAKEHOUSE)
        return await off_thread("compare_studies", _compare, lakehouse, workspace_id, study_id, left_run_id,
                                right_run_id, max_stats)

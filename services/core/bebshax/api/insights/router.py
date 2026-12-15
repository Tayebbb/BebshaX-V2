"""HTTP routes for the Insights extension: genome graph, research snapshot, history and compare."""
from __future__ import annotations

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, Request
from fastapi.concurrency import run_in_threadpool

from bebshax.api.workspaces import WorkspaceAccess, require_resource_access
from bebshax.data.models.runs import Run
from bebshax.data.models.studies import Study
from bebshax.errors import ApiError

from . import service

router = APIRouter(tags=["Insights"])
_require_run_read = require_resource_access(Run, writable=False)
_require_study_read = require_resource_access(Study, writable=False)
_RUN_ID = r"^run_[0-9A-Za-z]+$"


async def _lake(request: Request, fn, *args):
    lh = service.lakehouse(request)
    if lh is None:
        raise service.unavailable()
    from bebshax.lakehouse.reads import NotFound
    try:
        return await run_in_threadpool(fn, lh, *args)
    except NotFound:
        raise service.not_found() from None
    except ValueError as e:
        raise ApiError(422, "VALIDATION_ERROR", str(e)) from None


@router.get("/runs/{id}/genome")
async def get_run_genome_route(
    id: str, request: Request, access: Annotated[WorkspaceAccess, Depends(_require_run_read)],
    node_label: Literal["Run", "Claim", "Chunk", "Source", "Persona", "Scenario"] = "Run",
    node_id: Annotated[str | None, Query(max_length=120)] = None,
    hops: Annotated[int, Query(ge=1, le=2)] = 1,
) -> dict:
    """Bounded Customer Genome neighbourhood of a Run (≤ 2 hops, ≤ 30 nodes, this workspace only)."""
    start = node_id if node_id else id
    label = node_label if node_id else "Run"
    return await run_in_threadpool(service.genome, service.graph(request), access.workspace_id, id, label, start, hops)


@router.get("/runs/{id}/snapshot")
async def get_run_snapshot_route(
    id: str, request: Request, access: Annotated[WorkspaceAccess, Depends(_require_run_read)],
) -> dict:
    """The Run's results exactly as projected into the research lakehouse."""
    from bebshax.lakehouse.reads import snapshot
    out = await _lake(request, snapshot, access.workspace_id, id)
    return {**out, "projection": {"target": "LAKEHOUSE", "state": "DONE"}}


@router.get("/studies/{id}/history")
async def get_study_history_route(
    id: str, request: Request, access: Annotated[WorkspaceAccess, Depends(_require_study_read)],
) -> dict:
    """Research snapshots of a Study, oldest first."""
    from bebshax.lakehouse.reads import history
    rows = await _lake(request, history, access.workspace_id, id)
    return {"study_id": id, "snapshots": [{**r, "ingested_at": r["ingested_at"].isoformat()
                                            if hasattr(r["ingested_at"], "isoformat") else r["ingested_at"]}
                                           for r in rows]}


@router.get("/studies/{id}/compare")
async def compare_study_runs_route(
    id: str, request: Request, access: Annotated[WorkspaceAccess, Depends(_require_study_read)],
    left: Annotated[str, Query(pattern=_RUN_ID)], right: Annotated[str, Query(pattern=_RUN_ID)],
) -> dict:
    """Per-statistic comparison of two Runs of this Study."""
    from bebshax.lakehouse.reads import compare
    out = await _lake(request, compare, access.workspace_id, left, right)
    if out["study_id"] != id:      # runs of another study look missing, never compared
        raise service.not_found()
    return out

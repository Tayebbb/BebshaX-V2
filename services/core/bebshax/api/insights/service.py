"""Optional graph and lakehouse back ends for the Insights routes.

Both are feature-flagged: the graph needs NEO4J_URI, the lakehouse BEBSHAX_LAKEHOUSE_ROOT. They are opened
once per app and cached on app.state. Missing or broken stores never break the core API: the genome page
reports its projection state, the snapshot pages answer 503.
"""
from __future__ import annotations

import logging
import os

from fastapi import Request

from bebshax.errors import ApiError

log = logging.getLogger("bebshax.api.insights")
SYNTHETIC_LABELS = {"Persona", "Response", "Scenario", "Segment"}
_UNSET = object()


def _graph_from_env():
    if not os.environ.get("NEO4J_URI", "").strip():
        return None
    try:
        from bebshax.graph.store import GraphStore
        return GraphStore.from_env()
    except Exception:
        log.warning("Customer Genome graph disabled: NEO4J_* settings are incomplete", exc_info=True)
        return None


def _lakehouse_from_env():
    root = os.environ.get("BEBSHAX_LAKEHOUSE_ROOT", "").strip()
    if not root:
        return None
    try:
        from bebshax.lakehouse.store import Lakehouse
        return Lakehouse(root)
    except ImportError:
        log.warning("Research lakehouse disabled: its libraries are not installed", exc_info=True)
        return None


def graph(request: Request):
    state = request.app.state
    if getattr(state, "insights_graph", _UNSET) is _UNSET:
        state.insights_graph = _graph_from_env()
    return state.insights_graph


def lakehouse(request: Request):
    state = request.app.state
    if getattr(state, "insights_lakehouse", _UNSET) is _UNSET:
        state.insights_lakehouse = _lakehouse_from_env()
    return state.insights_lakehouse


def unavailable() -> ApiError:
    return ApiError(503, "SERVICE_UNAVAILABLE", "Research snapshots are not available on this deployment.")


def not_found() -> ApiError:
    return ApiError(404, "NOT_FOUND", "Resource not found.")


def genome(store, workspace_id: str, run_id: str, label: str, node_id: str, hops: int) -> dict:
    """Bounded neighbourhood; the projection block says why it may be empty."""
    if store is None:
        return {"run_id": run_id, "nodes": [], "projection": {"target": "GRAPH", "state": "DISABLED"}}
    try:
        if not store._run("MATCH (r:Run {workspace_id: $ws, id: $id}) RETURN count(r) AS c",
                          ws=workspace_id, id=run_id)[0]["c"]:
            return {"run_id": run_id, "nodes": [], "projection": {"target": "GRAPH", "state": "PENDING"}}
        found = store.neighbors(workspace_id, label, node_id, hops=hops)["nodes"]
    except Exception:
        log.warning("Customer Genome graph query failed", exc_info=True)
        return {"run_id": run_id, "nodes": [],
                "projection": {"target": "GRAPH", "state": "ERROR", "error_code": "GRAPH_UNAVAILABLE"}}
    nodes = [{"label": n["label"], "id": n["id"], "synthetic": n["label"] in SYNTHETIC_LABELS, "via": n["via"][:2]}
             for n in found]
    return {"run_id": run_id, "nodes": nodes, "projection": {"target": "GRAPH", "state": "DONE"}}

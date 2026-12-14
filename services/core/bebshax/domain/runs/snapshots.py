"""Immutable Study snapshots, budget resolution, and Run node-state derivation."""
from __future__ import annotations

from typing import Any

from bebshax.data.models.runs import NODES

NODE_NAMES: tuple[str, ...] = tuple(NODES.split())

DEFAULT_BUDGET: dict[str, Any] = {
    "max_usd": 5.0,
    "max_calls": 220,
    "max_tokens": 600_000,
}


def default_usage() -> dict[str, Any]:
    return {
        "calls": 0,
        "tokens_in": 0,
        "tokens_out": 0,
        "est_cost_usd": 0.0,
    }


def default_node_states() -> dict[str, str]:
    return {node: "PENDING" for node in NODE_NAMES}


def compute_node_states(events: list[dict[str, Any]]) -> dict[str, str]:
    """Derive per-node status map from ordered RunEvent rows."""
    states = default_node_states()
    for ev in events:
        node = ev.get("node")
        if node not in states:
            continue
        ev_type = ev.get("type")
        if ev_type == "node.started":
            states[node] = "RUNNING"
        elif ev_type == "node.completed":
            states[node] = "COMPLETED"
        elif ev_type == "node.failed":
            states[node] = "FAILED"
    return states


def resolve_budget(override: dict[str, Any] | None) -> dict[str, Any]:
    """Merge optional client budget overrides onto the default Run budget."""
    budget = dict(DEFAULT_BUDGET)
    if override:
        for key in ("max_usd", "max_calls", "max_tokens"):
            if override.get(key) is not None:
                budget[key] = override[key]
    return budget


def build_study_snapshot(
    study_row: dict[str, Any],
    scenario_rows: list[dict[str, Any]],
    ready_source_ids: list[str],
    *,
    pack_id: str,
    pack_slug: str,
    pack_version: int,
) -> dict[str, Any]:
    """Capture an immutable Study snapshot and pinned input references at Run acceptance."""
    ordered_scenarios = sorted(scenario_rows, key=lambda item: item["position"])
    return {
        "study_id": study_row["id"],
        "version": int(study_row["version"]),
        "title": study_row["title"],
        "decision_question": study_row["decision_question"],
        "context": study_row.get("context"),
        "market": dict(study_row["market"]),
        "lang": study_row["lang"],
        "persona_pack": study_row["persona_pack"],
        "pack": {
            "id": pack_id,
            "slug": pack_slug,
            "version": int(pack_version),
        },
        "scenarios": [
            {
                "id": row["id"],
                "position": int(row["position"]),
                "label": row["label"],
                "description": row["description"],
            }
            for row in ordered_scenarios
        ],
        "ready_source_ids": sorted(ready_source_ids),
    }

"""Panel read models: selected members, flattened responses, statistics and robustness verdicts."""
from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from bebshax.api.workspaces import WorkspaceAccess

from .service import ANSWER_KEYS, _record, load_run, response_id, step_update

FAKE_MANIFEST_HASH = "sha256:fake"


async def panel_state(session: AsyncSession, access: WorkspaceAccess, run_id: str) -> tuple[dict, dict]:
    run = await load_run(session, access, run_id)
    panel = (await step_update(session, access, run_id, "select_panel")).get("panel") or {}
    return run, panel


def members(run: dict, panel: dict) -> list[dict]:
    if panel.get("status") != "SELECTED":
        return []
    scores = panel.get("scores") or {}
    meta = dict(panel.get("selection_meta") or {})
    meta.setdefault("manifest_hash", FAKE_MANIFEST_HASH)
    out = []
    for rank, pid in enumerate(panel.get("persona_ids") or [], start=1):
        card = panel["cards"][pid]
        out.append({**_record(run), "persona_id": pid, "pack_id": card["pack_id"], "rank": rank,
                    "score": float(scores.get(pid, round(1 - (rank - 1) / 100, 3))), "card": card,
                    "selection_meta": meta})
    return out


def _artifacts(run: dict) -> dict:
    return run.get("fake_artifacts") or {}


def _question_ids(run: dict) -> list[str]:
    plan = run.get("plan") or {}
    return [q["id"] for q in plan.get("questions", []) if isinstance(q, dict) and "id" in q]


def responses(run: dict) -> list[dict]:
    """One row per (persona, scenario, variant, question), as the web contract reads them."""
    rows = []
    questions = _question_ids(run)
    for r in _artifacts(run).get("responses", []):
        answers = [a for a in r.get("answers") or [] if isinstance(a, dict) and a.get("question_id")]
        base = {**_record(run), "persona_id": r["persona_id"], "scenario_id": r["scenario_id"],
                "variant": r["variant"], "valid": bool(r.get("valid")), "model_call_id": None}
        if r.get("valid") and answers:
            for a in answers:
                q = a["question_id"]
                rows.append({**base, "id": response_id(run["id"], r["persona_id"], r["scenario_id"], r["variant"], q),
                             "question_id": q, "answer": {k: a[k] for k in ANSWER_KEYS if k in a}})
        else:
            for q in questions or ["q1"]:
                rows.append({**base, "id": response_id(run["id"], r["persona_id"], r["scenario_id"], r["variant"], q),
                             "question_id": q, "answer": None, "valid": False})
    return rows


def stat_out(run: dict, s: dict) -> dict:
    return {**_record(run), "id": s["stat_id"], "question_id": s["question_id"], "scenario_id": s.get("scenario_id"),
            "variant": s["variant"], "n": int(s["n"]), "kind": s["kind"], "value": s["value"]}


async def panel_stats(session: AsyncSession, access: WorkspaceAccess, run_id: str) -> dict:
    run = await load_run(session, access, run_id)
    raw = _artifacts(run).get("responses", [])
    base = [r for r in raw if r.get("variant") == "BASE"]
    verdicts = (await step_update(session, access, run_id, "robustness")).get("verdicts") or []
    return {
        "seed": int(run["seed"]),
        "n_valid": sum(1 for r in base if r.get("valid")),
        "n_invalid": sum(1 for r in base if not r.get("valid")),
        "stats": [stat_out(run, s) for s in _artifacts(run).get("stats", [])],
        "robustness": [_verdict(v) for v in verdicts],
    }


def _verdict(v: dict[str, Any]) -> dict:
    out = {"question_id": v["question_id"], "verdict": v["verdict"], "base_delta_stat_id": v["base_delta_stat_id"],
           "variants_checked": v.get("variants_checked", [])}
    if v.get("flipped_in"):
        out["flipped_in"] = v["flipped_in"]
    return out


def find_stat(run: dict, stat_id: str) -> dict | None:
    s = next((s for s in _artifacts(run).get("stats", []) if s.get("stat_id") == stat_id), None)
    return stat_out(run, s) if s else None


def find_response(run: dict, key: str) -> dict | None:
    """Resolve a RESPONSE citation (`persona_id:scenario_id:variant`) to its first answer row."""
    persona, _, rest = key.partition(":")
    scenario, _, variant = rest.partition(":")
    return next((r for r in responses(run) if (r["persona_id"], r["scenario_id"], r["variant"])
                 == (persona, scenario, variant)), None)

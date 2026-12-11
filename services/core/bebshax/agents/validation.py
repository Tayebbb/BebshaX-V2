"""Cross-field checks JSON Schema cannot express (contracts/README.md "Semantic rules").
Kept in sync with contracts/validate.py."""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

from jsonschema import Draft202012Validator

AGENT = Path(__file__).resolve().parents[4] / "contracts" / "agent"


@lru_cache(maxsize=None)
def schema(name: str) -> dict:
    """An agent schema without $schema/$id, ready to hand to a provider or nest."""
    s = json.loads((AGENT / f"{name}.schema.json").read_text(encoding="utf-8"))
    s.pop("$schema", None)
    s.pop("$id", None)
    return s


def list_of(name: str, key: str, max_items: int) -> dict:
    """Wrap an entity schema as {key: [entity]} for nodes that emit several (e.g. ClaimDrafts)."""
    return {"type": "object", "required": [key], "additionalProperties": False,
            "properties": {key: {"type": "array", "maxItems": max_items, "items": schema(name)}}}


def schema_errors(name: str, obj: dict) -> list[str]:
    v = Draft202012Validator(schema(name))
    return [f"{'/'.join(map(str, e.absolute_path)) or '<root>'}: {e.message[:160]}" for e in v.iter_errors(obj)]


def plan_errors(plan: dict) -> list[str]:
    out = []
    qids = [q["id"] for q in plan["questions"]]
    hids = {h["id"] for h in plan["hypotheses"]}
    if len(qids) != len(set(qids)):
        out.append("duplicate question ids")
    if len(hids) != len(plan["hypotheses"]):
        out.append("duplicate hypothesis ids")
    for q in plan["questions"]:
        has = "options" in q
        if (q["kind"] == "CHOICE") != has:
            out.append(f"{q['id']}: options must be present exactly when kind is CHOICE")
        if has and len({o.strip().lower() for o in q["options"]}) != len(q["options"]):
            out.append(f"{q['id']}: duplicate options")
        if q.get("hypothesis_id") and q["hypothesis_id"] not in hids:
            out.append(f"{q['id']}: unknown hypothesis {q['hypothesis_id']}")
    ps = plan["panel_spec"]
    if ps["min_personas"] > ps["size"]:
        out.append("min_personas > size")
    f = ps["facets"]
    if "age_min" in f and "age_max" in f and f["age_min"] > f["age_max"]:
        out.append("age_min > age_max")
    if plan["sensitivity"]["enabled"] and not plan["sensitivity"]["variants"]:
        out.append("sensitivity enabled with no variants")
    return out


def answer_errors(answers: list[dict], questions: list[dict]) -> list[str]:
    """`questions` as shown to this persona (options already reordered for REORDER)."""
    out = []
    qs = {q["id"]: q for q in questions}
    seen = [a["question_id"] for a in answers]
    if sorted(seen) != sorted(qs):
        out.append(f"answers must cover each question exactly once, got {seen}")
    for a in answers:
        q = qs.get(a["question_id"])
        if not q:
            continue
        need = {"LIKERT5": "likert", "CHOICE": "choice", "OPEN": "text"}[q["kind"]]
        present = {k for k in ("likert", "choice", "text") if k in a}
        if present != {need}:
            out.append(f"{q['id']}: needs only '{need}', got {sorted(present)}")
        elif need == "choice" and a["choice"] not in q["options"]:
            out.append(f"{q['id']}: choice not among the options")
    return out

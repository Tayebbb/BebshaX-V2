"""Cross-field checks JSON Schema cannot express (contracts/README.md "Semantic rules").
Contract rules are imported from contracts/validate.py, so the server and the fixtures can never
disagree. Planner quality rules (stricter, for model output only) live here."""
from __future__ import annotations

import importlib.util
import json
from functools import lru_cache
from pathlib import Path

from jsonschema import Draft202012Validator

from .policy import normalize, pattern

CONTRACTS = Path(__file__).resolve().parents[4] / "contracts"
AGENT = CONTRACTS / "agent"


def _load_contract_rules():
    spec = importlib.util.spec_from_file_location("bebshax_contract_rules", CONTRACTS / "validate.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


contract_rules = _load_contract_rules()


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
    """Contract rules: apply to model plans and to plans the founder edits."""
    return contract_rules.plan_rules(plan)


def policy_verdict_errors(verdict: dict) -> list[str]:
    return contract_rules.policy_rules(verdict)


# Leading or loaded wording (rubric criterion "no leading questions", 08 §3). English + Bangla.
_LEADING = [pattern(p) for p in (
    r"\b(?:don'?t|wouldn'?t|won'?t|isn'?t|aren'?t|doesn'?t)\s+you\s+(?:agree|think|love|like|prefer|want)\b",
    r"\b(?:wouldn'?t|won'?t)\s+it\s+be\b",
    r"\bhow\s+much\s+(?:do|would)\s+you\s+(?:love|enjoy)\b",
    r"\b(?:obviously|clearly|surely|everyone\s+knows|of\s+course)\b",
    r"\b(?:amazing|revolutionary|best[- ]in[- ]class|unbeatable)\b",
    r"তাই\s+না\s*[?？]", r"\bনিশ্চয়ই\b", r"\bঅবশ্যই\b",
)]


def plan_quality_errors(plan: dict) -> list[str]:
    """Contract rules plus what makes a plan usable. Fed back to the Planner as a repair."""
    out = plan_errors(plan)
    covered = {q.get("hypothesis_id") for q in plan["questions"]}
    for h in plan["hypotheses"]:
        if h["id"] not in covered:
            out.append(f"{h['id']}: no question tests this hypothesis")
    if all(q["kind"] == "OPEN" for q in plan["questions"]):
        out.append("at least one LIKERT5 or CHOICE question is needed for statistics")
    for q in plan["questions"]:
        if normalize(q["paraphrase"]) == normalize(q["text"]):
            out.append(f"{q['id']}: paraphrase must reword the question, not repeat it")
        for text in (q["text"], q["paraphrase"]):
            t = normalize(text)
            if any(p.search(t) for p in _LEADING):
                out.append(f"{q['id']}: leading or loaded wording; ask neutrally")
                break
    if not plan["evidence_queries"]:
        out.append("give at least one evidence search query")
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

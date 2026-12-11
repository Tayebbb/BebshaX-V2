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


# Persona fidelity (S1, 08 §3): an answer must not contradict the card or break the role-play.
# Only unambiguous age statements: "34 years old", "aged 34", "my age is 34", "৩৪ বছর বয়সী", "বয়স ৩৪".
# Not "I am 20 minutes away" or "১৫ বছর ধরে" (for 15 years): a false hit would invalidate a good answer.
_AGE_CLAIM = pattern(r"\b(\d{1,3})\s*(?:-\s*)?(?:years?|yrs?)(?:\s*|-)old\b|\baged\s+(\d{1,3})\b"
                     r"|\bmy\s+age\s+is\s+(\d{1,3})\b|(\d{1,3})\s*বছর\s*(?:বয়সী|বয়সি|বয়স)|বয়স\s*(\d{1,3})")
_OUT_OF_ROLE = pattern(r"\b(?:as\s+an?\s+(?:ai|language\s+model|assistant)|i\s*(?:am|'m)\s+an?\s+(?:ai|language\s+model|"
                       r"chatbot|assistant)|i\s+(?:cannot|can't)\s+have\s+(?:opinions|preferences))\b"
                       r"|এআই\s+হিসেবে|ভাষা\s+মডেল")


def fidelity_errors(answers: list[dict], card: dict) -> list[str]:
    """Cheap deterministic part of the fidelity check (the LLM-judge part is EV-02): no stated age
    that contradicts the card, and no stepping out of the role ("as an AI…")."""
    out = []
    age = (card.get("fields", {}).get("age") or {}).get("value")
    for a in answers:
        for field in ("text", "rationale_short"):
            t = normalize(a.get(field) or "")
            if not t:
                continue
            if _OUT_OF_ROLE.search(t):
                out.append(f"{a['question_id']}: answer as the persona, not as an AI")
            if isinstance(age, int):
                for m in _AGE_CLAIM.finditer(t):
                    n = next((int(g) for g in m.groups() if g), None)
                    if n is not None and 10 <= n <= 110 and abs(n - age) > 1:
                        out.append(f"{a['question_id']}: the persona is {age}, not {n}")
                        break
    return out

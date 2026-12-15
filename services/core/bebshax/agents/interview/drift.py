"""Interview drift and contradiction detection (AI-10, 08 §3: recall ≥ 0.8, false-positive rate ≤ 0.2).

A stated fact drifts when it disagrees with the identity card (card fields and the persona's own survey
answers), or, for facts the card does not hold, with a fact stated earlier in the same interview:
- Likert: a difference of 2 or more points (1 point is ordinary rewording noise);
- choice and card fields: any different value (case and surrounding space ignored);
- age: any different number.
Facts about questions or scenarios the persona never answered cannot be checked and are reported as such.
"""
from __future__ import annotations

LIKERT_TOLERANCE = 1


def _norm(v):
    return v.strip().casefold() if isinstance(v, str) else v


def _disagree(about: str, known, stated) -> bool:
    if about.startswith("q") and isinstance(known, int) and not isinstance(known, bool):
        return not isinstance(stated, int) or abs(stated - known) > LIKERT_TOLERANCE
    if about == "age":
        try:
            return int(stated) != int(known)
        except (TypeError, ValueError):
            return True
    return _norm(stated) != _norm(known)


def check(card_facts: dict, earlier: dict, stated: list[dict]) -> tuple[list[dict], list[str]]:
    """Returns (drift findings, unverifiable `about` keys). `earlier` maps about → value said in earlier turns."""
    findings, unverifiable = [], []
    for f in stated:
        about, value = f["about"], f["value"]
        if about in card_facts:   # the card is the truth: returning to it after a slip is not drift
            if _disagree(about, card_facts[about], value):
                findings.append({"about": about, "stated": value, "expected": card_facts[about], "source": "CARD"})
        elif about in earlier:
            if _disagree(about, earlier[about], value):
                findings.append({"about": about, "stated": value, "expected": earlier[about], "source": "EARLIER_TURN"})
        else:
            unverifiable.append(about)
    return findings, unverifiable


def card_facts(card: dict, responses: list[dict]) -> dict:
    """Identity card facts: card fields plus this persona's valid BASE survey answers."""
    facts = {k: v["value"] for k, v in card.get("fields", {}).items() if k in ("age", "occupation", "first_language")}
    for r in responses:
        if r.get("variant", "BASE") != "BASE" or not r.get("valid"):
            continue
        for a in r["answers"]:
            v = a.get("likert", a.get("choice"))
            if v is not None:
                facts[f"{a['question_id']}@{r['scenario_id']}"] = v
    return facts

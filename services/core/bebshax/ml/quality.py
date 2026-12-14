"""Deterministic simulation-quality flags for a synthetic panel (AX-BE-06, 10 §7 "Simulation quality").

Four checks, all rule-based and reproducible:
- DUPLICATE_RESPONSES: different personas giving identical answers (closed answers equal and open text equal
  after normalisation), or near-identical open text (token Jaccard ≥ 0.9), in the same scenario and variant;
- INVALID_RATE: share of responses stored as invalid above the threshold (default 20%);
- ATTRIBUTE_CONFLICT: a persona card outside the study's requested facets (age range, region/language);
- HOMOGENEITY: one answer given by ≥ 90% of a scenario's valid respondents to a closed question (n ≥ 8).
Flags describe the simulated panel only. They never claim anything about the real population, never drop or
repair responses, and never produce a quality score. Inputs are not modified.
"""
from __future__ import annotations

import re
from collections import Counter, defaultdict
from itertools import combinations

NOTE = "About the simulated panel only; says nothing about how real customers would answer."
_WORD = re.compile(r"\w+", re.UNICODE)


def _tokens(text: str) -> frozenset[str]:
    return frozenset(w.casefold() for w in _WORD.findall(text or ""))


def _closed(answer: dict):
    return answer.get("likert", answer.get("choice"))


def _signature(answers: list[dict]) -> tuple:
    return tuple(sorted((a["question_id"], str(_closed(a)), " ".join(sorted(_tokens(a.get("text", "")))))
                        for a in answers))


def _flag(code: str, message: str, refs: list[str], **extra) -> dict:
    return {"code": code, "severity": "WARN", "message": message, "count": len(refs), "refs": refs[:20],
            "note": NOTE, **extra}


def duplicates(responses: list[dict], near: float = 0.9) -> list[dict]:
    groups: dict[tuple, list[dict]] = defaultdict(list)
    for r in responses:
        if r.get("valid") and r.get("answers"):
            groups[(r["scenario_id"], r["variant"])].append(r)
    pairs = []
    for (scn, variant), rs in sorted(groups.items()):
        rs = sorted(rs, key=lambda r: r["persona_id"])
        for a, b in combinations(rs, 2):
            same = _signature(a["answers"]) == _signature(b["answers"])
            texts_a = _tokens(" ".join(x.get("text", "") for x in a["answers"]))
            texts_b = _tokens(" ".join(x.get("text", "") for x in b["answers"]))
            union = texts_a | texts_b
            close = len(union) >= 5 and len(texts_a & texts_b) / len(union) >= near
            if same or close:
                pairs.append(f"{a['persona_id']}~{b['persona_id']}@{scn}:{variant}")
    if not pairs:
        return []
    return [_flag("DUPLICATE_RESPONSES", f"{len(pairs)} pair(s) of personas gave identical or near-identical answers.",
                  pairs)]


def invalid_rate(responses: list[dict], warn_above: float = 0.2) -> list[dict]:
    if not responses:
        return []
    bad = [f"{r['persona_id']}@{r['scenario_id']}:{r['variant']}" for r in responses if not r.get("valid")]
    rate = len(bad) / len(responses)
    if rate <= warn_above:
        return []
    return [_flag("INVALID_RATE", f"{rate:.0%} of panel responses were invalid (threshold {warn_above:.0%}).", bad,
                  rate=round(rate, 4))]


def attribute_conflicts(cards: list[dict], facets: dict) -> list[dict]:
    lo, hi = facets.get("age_min"), facets.get("age_max")
    lang = facets.get("first_language")
    out = []
    for card in sorted(cards, key=lambda c: c["persona_id"]):
        f = card.get("fields") or {}
        age = (f.get("age") or {}).get("value")
        if isinstance(age, int) and ((lo is not None and age < lo) or (hi is not None and age > hi)):
            out.append(f"{card['persona_id']}:age={age}")
        fl = (f.get("first_language") or {}).get("value")
        if lang and fl and fl != lang:
            out.append(f"{card['persona_id']}:first_language={fl}")
    if not out:
        return []
    return [_flag("ATTRIBUTE_CONFLICT", f"{len(out)} persona attribute(s) fall outside the study's requested facets.",
                  out)]


def homogeneity(responses: list[dict], questions: list[dict], share: float = 0.9, min_n: int = 8) -> list[dict]:
    closed = {q["id"] for q in questions if q.get("kind") in ("LIKERT5", "CHOICE")}
    by: dict[tuple, list] = defaultdict(list)
    for r in responses:
        if r.get("valid") and r["variant"] == "BASE":
            for a in r.get("answers", []):
                if a["question_id"] in closed and _closed(a) is not None:
                    by[(a["question_id"], r["scenario_id"])].append(str(_closed(a)))
    refs = []
    for (q, scn), vals in sorted(by.items()):
        if len(vals) >= min_n:
            value, n = Counter(vals).most_common(1)[0]
            if n / len(vals) >= share:
                refs.append(f"{q}@{scn}={value} ({n}/{len(vals)})")
    if not refs:
        return []
    return [_flag("HOMOGENEITY", f"{len(refs)} closed question(s) got the same answer from at least {share:.0%} "
                  "of simulated respondents.", refs)]


def quality_flags(responses: list[dict], *, questions: list[dict] = (), cards: list[dict] = (),
                  facets: dict | None = None) -> list[dict]:
    """All flags for one run, in a fixed order. Empty list = nothing to warn about."""
    return (duplicates(responses) + invalid_rate(responses) + attribute_conflicts(list(cards), facets or {})
            + homogeneity(responses, list(questions)))

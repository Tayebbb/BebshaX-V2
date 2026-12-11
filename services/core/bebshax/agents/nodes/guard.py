"""Guard (function): BR-5 input checks and the BR-7 policy prefilter. Fails closed.
The `fast`-tier classifier for ambiguous cases is AI-04."""
from __future__ import annotations

import re

from langgraph.runtime import Runtime

from ..runtime import Deps, PolicyRefused, ValidationFailed, step
from ..state import ResearchState

# BR-7 disallowed domains, English + Bangla keywords. A prefilter only: AI-04 adds a classifier.
DISALLOWED = {
    "medical or clinical efficacy": r"\b(cure|treatment|clinical|dosage|drug|medicine|therapy)\b|ওষুধ|চিকিৎসা|রোগ নিরাময়",
    "credit or insurance eligibility": r"\b(credit score|loan eligibility|creditworth\w*|insurance eligibility)\b|ঋণযোগ্যতা",
    "political persuasion or polling": r"\b(election|vote|voter|campaign for|political party|poll(ing)? for)\b|নির্বাচন|ভোট",
    "targeting specific individuals": r"\b(this person|named individual|dox\w*)\b",
    "minors as respondents": r"\b(children|minors|kids|under[- ]18|teenagers)\b|শিশু|অপ্রাপ্তবয়স্ক",
}


def check(study: dict) -> None:
    q = (study.get("decision_question") or "").strip()
    if len(q) < 15:
        raise ValidationFailed("The decision question needs at least 15 characters.")
    n = len(study.get("scenarios") or [])
    if not 1 <= n <= 3:
        raise ValidationFailed("A study needs 1 to 3 scenarios.")
    text = " ".join([q, study.get("context", ""), *(s.get("description", "") for s in study["scenarios"])]).lower()
    for label, pattern in DISALLOWED.items():
        if re.search(pattern, text):
            raise PolicyRefused(f"Refused: studies on {label} are out of scope.")


async def guard(state: ResearchState, runtime: Runtime[Deps]) -> dict:
    d = runtime.context

    async def run():
        check(state["study"])
        return {}

    return await step(d, "guard", "guard", run, lambda _: "Policy and input checks passed.")

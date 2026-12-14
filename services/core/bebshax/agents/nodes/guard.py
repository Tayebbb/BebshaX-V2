"""Guard (function + `fast` classifier): BR-5 input checks and the BR-7 policy (see agents/policy.py).

Order: input checks -> keyword prefilter -> classifier only when the prefilter is unsure.
A HARD keyword refuses at once and no model can overrule it. The classifier can only refuse more.
If the classifier cannot give a valid answer the error propagates and the run stops (fail closed).
"""
from __future__ import annotations

from langgraph.runtime import Runtime

from ...llm import FailureKind, ProviderError, Tier
from .. import policy
from ..runtime import Deps, PolicyRefused, ValidationFailed, step
from ..state import ResearchState
from ..validation import policy_verdict_errors, schema
from ._llm import request

MAX_LEN = {"title": 200, "decision_question": 1000, "context": 4000, "label": 120, "description": 2000}


def check_input(study: dict) -> None:
    q = (study.get("decision_question") or "").strip()
    if len(q) < 15:
        raise ValidationFailed("The decision question needs at least 15 characters.")
    scenarios = study.get("scenarios") or []
    if not 1 <= len(scenarios) <= 3:
        raise ValidationFailed("A study needs 1 to 3 scenarios.")
    labels = [policy.normalize(s.get("label", "")) for s in scenarios]
    if len(set(labels)) != len(labels):
        raise ValidationFailed("Each scenario needs a different label.")
    for k in ("title", "decision_question", "context"):
        if len(study.get(k) or "") > MAX_LEN[k]:
            raise ValidationFailed(f"The {k.replace('_', ' ')} is longer than {MAX_LEN[k]} characters.")
    for s in scenarios:
        for k in ("label", "description"):
            if len(s.get(k) or "") > MAX_LEN[k]:
                raise ValidationFailed(f"A scenario {k} is longer than {MAX_LEN[k]} characters.")


async def classify(d: Deps, texts: list[str], sc: policy.Screen, step_key: str, seed: int | None) -> dict:
    """Ask the classifier about an ambiguous study or plan. Raises PolicyRefused on REFUSE."""
    req = request("policy_classifier", Tier.REASONING, {"flags": sc.soft_categories},
                  schema=schema("policy_verdict"), step_key=step_key, seed=seed, cache=True,
                  untrusted=[{"id": "study", "text": "\n".join(t for t in texts if t)}], max_output_tokens=256)
    try:
        verdict = (await d.gateway.generate(req, d.llm_ctx, max_repairs=1, check=policy_verdict_errors)).data
    except ProviderError as err:
        if err.kind is FailureKind.SAFETY_BLOCK:  # the provider itself would not read the study
            raise PolicyRefused(policy.REFUSAL_UNSAFE) from None
        raise
    if verdict["decision"] == "REFUSE":
        raise PolicyRefused(policy.REFUSAL[policy.Category(verdict["category"])])
    return verdict


async def screen_or_refuse(d: Deps, texts: list[str], step_key: str, seed: int | None) -> str:
    """Prefilter, then the classifier if needed. Returns a short note for the node summary."""
    sc = policy.screen(*texts)
    if sc.hard:
        raise PolicyRefused(policy.refusal_for_hard(sc))
    if not sc.soft:
        return "no policy flags"
    await classify(d, texts, sc, step_key, seed)
    return f"reviewed and allowed ({', '.join(c.lower() for c in sc.soft_categories)})"


async def guard(state: ResearchState, runtime: Runtime[Deps]) -> dict:
    d = runtime.context

    async def run():
        check_input(state["study"])
        note = await screen_or_refuse(d, policy.study_texts(state["study"]), "guard:policy", state.get("seed"))
        return {"note": note}

    await step(d, "guard", "guard", run, lambda o: f"Input and policy checks passed: {o['note']}.")
    return {}

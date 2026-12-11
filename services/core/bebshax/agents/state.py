"""Graph state (05 §1). Large payloads live in the DataStore; state keeps ids, counters and small
objects. Everything here is checkpointed, so it must stay JSON-like."""
from __future__ import annotations

import operator
from typing import Annotated, TypedDict


class ResearchState(TypedDict, total=False):
    run_id: str
    workspace_id: str
    mode: str                 # LIVE | LOCAL | FAKE | REPLAY
    seed: int
    lang: str                 # en | bn
    persona_pack: str         # usa | bn_in_proxy
    study: dict               # snapshot: decision_question, context, scenarios[{id,label,description}], market
    plan: dict                # ResearchPlan (contracts/agent/research_plan.schema.json)
    plan_version: int
    evidence: list[dict]      # EVIDENCE ClaimDrafts, all passes
    synthetic_claims: list[dict]
    panel: dict               # {status, persona_ids, cards, abstain_reason?}
    responses: Annotated[list[dict], operator.add]  # fan-out refs {persona_id, scenario_id, variant, valid}
    stats_ready: bool
    robustness: list[dict]    # verdicts
    sweep: dict               # {variants run, dropped {variant: reason}} (AI-09)
    critique: dict            # {claims: {ref: {support, reason, check}}, contradictions, gaps}
    replans_used: int
    want_replan: bool
    extra_queries: list[str]
    searched: list[str]       # every evidence query already run (AI-11 dedupe)
    brief: dict               # {brief_id, claim_counts, withheld_claims}

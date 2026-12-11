"""Evidence Analyst (LLM + search_evidence). Skeleton: one search per planned query (max 6), then
one extraction call over the retrieved passages, which are passed as untrusted blocks.
AI-05 lets the model choose its own searches within the same 6-call limit."""
from __future__ import annotations

from langgraph.runtime import Runtime
from langgraph.types import Command

from ...llm import Tier
from ..runtime import Deps, step
from ..state import ResearchState
from ..validation import list_of
from ._llm import request

MAX_SEARCHES = 6


async def evidence_analyst(state: ResearchState, runtime: Runtime[Deps]) -> Command:
    d = runtime.context
    pass_no = state.get("replans_used", 0)
    key = f"evidence:{pass_no}"
    queries = (state.get("extra_queries") or []) if pass_no else state["plan"]["evidence_queries"]
    existing = state.get("evidence") or []

    async def run():
        chunks: dict[str, dict] = {}
        for i, q in enumerate(queries[:MAX_SEARCHES]):
            await d.check_cancel()
            res = await d.tool("evidence_analyst", "search_evidence", {"query": q, "k": 4}, key, f"s{i}")
            for h in res["hits"]:
                chunks.setdefault(h["chunk_id"], h)
        if not chunks:
            return {"evidence": existing, "sources": [], "dropped": 0}
        req = request("evidence_analyst", Tier.FAST,
                      {"lang": state["lang"], "hypotheses": state["plan"]["hypotheses"]},
                      schema=list_of("claim_draft", "claims", 20), step_key=key, seed=state["seed"],
                      untrusted=[{"id": c["chunk_id"], "text": c["text"]} for c in chunks.values()])
        drafts = (await d.gateway.generate(req, d.llm_ctx)).data["claims"]
        kept = [c for c in drafts if c["type"] != "EVIDENCE" or any(x["target_kind"] == "CHUNK" for x in c["citations"])]
        start = len(existing) + 1
        renumbered = [{**c, "ref": f"c{start + i}"} for i, c in enumerate(kept)]
        return {"evidence": existing + renumbered, "sources": sorted({c["source_id"] for c in chunks.values()}),
                "dropped": len(drafts) - len(kept)}

    out = await step(d, "evidence_analyst", key, run, lambda o: (
        f"Extracted {len(o['evidence']) - len(existing)} cited claims from {len(o['sources'])} sources; "
        f"{o['dropped']} uncited draft(s) dropped."))
    await d.emit("evidence.claims_extracted", "evidence_analyst",
                 {"count": len(out["evidence"]) - len(existing), "dropped_uncited": out["dropped"],
                  "source_ids": out["sources"]}, f"{key}:extracted")
    await d.emit_budget(key)
    # First pass joins the panel branch; after a replan it goes straight back to the Critic.
    return Command(update={"evidence": out["evidence"]}, goto="critic" if pass_no else "evidence_done")


async def evidence_done(state: ResearchState) -> dict:
    return {}

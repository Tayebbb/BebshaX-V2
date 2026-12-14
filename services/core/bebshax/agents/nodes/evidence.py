"""Evidence Analyst (AI-05, 05 §2): an LLM search loop over search_evidence, then claim extraction.

Per pass (first pass, or the one replan):
  1. Search loop. The model sees the hypotheses, the planned (or gap) queries as suggestions, and
     short snippets of what it has found so far, and returns an EvidenceSearchStep: SEARCH with 1–3
     queries, or FINISH. Server-enforced: ≤ 6 searches (≤ 3 on a replan), ≤ 3 decisions, a repeated
     query is skipped, at least one search happens. If the model cannot give a valid step, the loop
     falls back to the planned queries, so a bad answer cannot leave the brief without evidence.
  2. Extraction. One call over the retrieved passages, each in an escaped <untrusted_source> block.
  3. Deterministic clean-up: only EVIDENCE claims are kept; a claim with no CHUNK citation is dropped;
     duplicates are dropped; unknown hypothesis ids are removed; every claim is attributed to its
     source ("Source X states…", E17) by a fixed template when the model did not attribute it.
     A citation to a passage that was never retrieved is kept: the Critic's resolve_citation marks it
     UNSUPPORTED and it is withheld, which is the visible check (BR-2).

This node can only search and read back passages it found (no write tools, 05 §5). Every decision
and the extraction are separate steps, so a resumed run repeats none of them.

Stored steps keep references only (chunk id, source, offsets, score), never the passage text
(BE-06: copied Source text must not outlive its Source in Run state). The text lives in the
per-process Deps.passages cache; after a restart it is read back through resolve_citation, which
honours the Run's workspace and Source retention. A passage whose Source was deleted or expired in
between is dropped instead of being searched again.
"""
from __future__ import annotations

from langgraph.runtime import Runtime
from langgraph.types import Command

from ...llm import InvalidOutput, Tier
from ..policy import normalize, pattern
from ..runtime import Deps, step
from ..state import ResearchState
from ..validation import contract_rules, list_of, schema
from ._llm import request

MAX_SEARCHES = 6
MAX_SEARCHES_REPLAN = 3
MAX_DECISIONS = 3
HITS_PER_SEARCH = 4
MAX_PASSAGES = 16
MAX_CLAIMS = 20
SNIPPET = 240

_ATTRIBUTED = pattern(r"\b(?:according\s+to|states?|stated|reports?|reported|says|said|claims?|claimed|notes?|"
                      r"found|finds|shows?|survey(?:ed)?|cites?)\b|অনুযায়ী|মতে|বলছে|বলেছে|জানিয়েছে|উল্লেখ")
_ATTRIBUTION = {"en": "{title} states: {text}", "bn": "{title}-এর তথ্য অনুযায়ী: {text}"}


def _snippets(chunks: dict[str, dict]) -> list[dict]:
    return [{"id": c["chunk_id"], "text": f"[{c.get('source_title', c['source_id'])}] {c['text'][:SNIPPET]}"}
            for c in chunks.values()]


def _ref(hit: dict) -> dict:
    """What a stored step may keep about a passage: everything except its text."""
    return {k: v for k, v in hit.items() if k != "text"}


async def hydrate(d: Deps, refs: dict[str, dict]) -> dict[str, dict]:
    """Attach passage text to stored references, dropping passages that no longer resolve."""
    out: dict[str, dict] = {}
    for cid, ref in refs.items():
        text = d.passages.get(cid)
        if text is None:
            r = await d.tools.call("resolve_citation", {"target_kind": "CHUNK", "target_id": cid}, d.scope,
                                   node="evidence_analyst")
            if not r["resolved"] or not r.get("text"):
                continue  # Source deleted or expired since the search: never re-searched, just gone
            text = d.passages[cid] = r["text"]
        out[cid] = {**ref, "text": text}
    return out


async def _search(d: Deps, key: str, turn: int, queries: list[str], chunks: dict[str, dict]) -> list[dict]:
    done = []
    for j, q in enumerate(queries):
        await d.check_cancel()
        res = await d.tool("evidence_analyst", "search_evidence", {"query": q, "k": HITS_PER_SEARCH}, key, f"t{turn}q{j}")
        for h in res["hits"]:
            d.passages.setdefault(h["chunk_id"], h["text"])
            chunks.setdefault(h["chunk_id"], _ref(h))
        done.append({"query": q, "hits": len(res["hits"])})
    return done


async def search_loop(d: Deps, state: ResearchState, key: str, suggestions: list[str], limit: int) -> dict:
    """Returns {"searches": [{query, hits}], "chunks": {...}, "fallback": bool}."""
    chunks: dict[str, dict] = {}
    searches: list[dict] = []
    seen: set[str] = set()
    fallback = False

    for turn in range(MAX_DECISIONS):
        remaining = limit - len(searches)
        if remaining <= 0:
            break

        async def decide(turn=turn, remaining=remaining):
            req = request("evidence_search", Tier.FAST, {
                "lang": state["lang"], "decision_question": state["study"]["decision_question"],
                "hypotheses": state["plan"]["hypotheses"], "suggested_queries": suggestions,
                "searches_done": searches, "searches_left": remaining},
                schema=schema("evidence_search"), step_key=f"{key}:decide{turn}", seed=state["seed"], cache=True,
                untrusted=_snippets(chunks), max_output_tokens=512)
            try:
                res = await d.gateway.generate(req, d.llm_ctx, max_repairs=1, check=contract_rules.search_step_rules)
                return {"action": res.data["action"], "queries": res.data["queries"], "fallback": False}
            except InvalidOutput:
                return {"action": "SEARCH", "queries": [], "fallback": True}

        decision = await step(d, "evidence_analyst", f"{key}:decide{turn}", decide, events=False)
        if decision["fallback"]:
            fallback = True
            wanted = suggestions
        elif decision["action"] == "FINISH":
            if searches:
                break
            wanted = suggestions[:1]  # at least one search before finishing
        else:
            wanted = decision["queries"]

        fresh = []
        for q in wanted:
            n = normalize(q)
            if n and n not in seen:
                seen.add(n)
                fresh.append(q[:300])
        fresh = fresh[:remaining]
        if not fresh:
            break  # nothing new to search: stop instead of spending decisions

        async def run_turn(turn=turn, fresh=fresh):
            local: dict[str, dict] = {}
            done = await _search(d, key, turn, fresh, local)
            return {"searches": done, "chunks": local}

        out = await step(d, "evidence_analyst", f"{key}:search{turn}", run_turn, events=False)
        searches += out["searches"]
        for cid, c in (await hydrate(d, out["chunks"])).items():
            chunks.setdefault(cid, c)
        if decision["fallback"]:
            break
    return {"searches": searches, "chunks": chunks, "fallback": fallback}


def clean_claims(drafts: list[dict], chunks: dict[str, dict], hypothesis_ids: set[str], lang: str,
                 start: int) -> tuple[list[dict], dict]:
    """Deterministic rules applied to the model's claims. Returns (claims, drop counts)."""
    kept, seen = [], set()
    counts = {"uncited": 0, "not_evidence": 0, "duplicate": 0, "attributed": 0}
    for c in drafts:
        if c["type"] != "EVIDENCE":
            counts["not_evidence"] += 1  # SYNTHETIC/ASSUMPTION claims come from stats and the Critic, never from sources
            continue
        cites = [x for x in c["citations"] if x["target_kind"] == "CHUNK"]
        if not cites:
            counts["uncited"] += 1
            continue
        n = normalize(c["text"])
        if n in seen:
            counts["duplicate"] += 1
            continue
        seen.add(n)
        text = c["text"]
        if not _ATTRIBUTED.search(normalize(text)):
            src = chunks.get(cites[0]["target_id"])
            title = (src or {}).get("source_title") or (src or {}).get("source_id") or "The source"
            text = _ATTRIBUTION["bn" if lang == "bn" else "en"].format(title=title, text=text)[:600]
            counts["attributed"] += 1
        claim = {"type": "EVIDENCE", "section": "EVIDENCE", "text": text, "citations": cites}
        if c.get("hypothesis_id") in hypothesis_ids:
            claim["hypothesis_id"] = c["hypothesis_id"]
        kept.append(claim)
    kept = kept[:MAX_CLAIMS]
    return [{"ref": f"c{start + i}", **c} for i, c in enumerate(kept)], counts


async def evidence_analyst(state: ResearchState, runtime: Runtime[Deps]) -> Command:
    d = runtime.context
    pass_no = state.get("replans_used", 0)
    key = f"evidence:{pass_no}"
    existing = state.get("evidence") or []
    suggestions = list(state.get("extra_queries") or []) if pass_no else list(state["plan"]["evidence_queries"])
    limit = MAX_SEARCHES_REPLAN if pass_no else MAX_SEARCHES

    async def run():
        found = await search_loop(d, state, key, suggestions, limit)
        chunks = found["chunks"]
        base = {"searches": len(found["searches"]), "fallback": found["fallback"],
                "queries": [x["query"] for x in found["searches"]]}
        if not chunks:
            return {**base, "evidence": existing, "sources": [], "dropped": 0, "uncited": 0, "attributed": 0}
        best = sorted(chunks.values(), key=lambda c: -c.get("score", 0))[:MAX_PASSAGES]
        req = request("evidence_analyst", Tier.FAST,
                      {"lang": state["lang"], "decision_question": state["study"]["decision_question"],
                       "hypotheses": state["plan"]["hypotheses"]},
                      schema=list_of("claim_draft", "claims", MAX_CLAIMS), step_key=f"{key}:extract",
                      seed=state["seed"], cache=True,
                      untrusted=[{"id": c["chunk_id"], "text": f"[{c.get('source_title', c['source_id'])}] {c['text']}"}
                                 for c in best])
        drafts = (await d.gateway.generate(req, d.llm_ctx)).data["claims"]
        claims, counts = clean_claims(drafts, chunks, {h["id"] for h in state["plan"]["hypotheses"]},
                                      state["lang"], len(existing) + 1)
        return {**base, "evidence": existing + claims, "sources": sorted({c["source_id"] for c in best}),
                "dropped": counts["uncited"] + counts["not_evidence"] + counts["duplicate"], "uncited": counts["uncited"],
                "attributed": counts["attributed"]}

    out = await step(d, "evidence_analyst", key, run, lambda o: (
        f"{o['searches']} searches{' (planned queries used)' if o['fallback'] else ''}; "
        f"{len(o['evidence']) - len(existing)} cited claims from {len(o['sources'])} sources; "
        f"{o['dropped']} draft(s) dropped."))
    await d.emit("evidence.claims_extracted", "evidence_analyst",
                 {"count": len(out["evidence"]) - len(existing), "dropped_uncited": out["uncited"],
                  "source_ids": out["sources"]}, f"{key}:extracted")
    await d.emit_budget(key)
    # First pass joins the panel branch; after a replan it goes straight back to the Critic.
    searched = list(state.get("searched") or []) + out.get("queries", [])
    return Command(update={"evidence": out["evidence"], "searched": searched},
                   goto="critic" if pass_no else "evidence_done")


async def evidence_done(state: ResearchState) -> dict:
    return {}

"""Build one published Run's canonical record from Postgres, in the shape the graph and lakehouse take."""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from bebshax.data.models import Citation, Claim, PanelResponse, PanelStat, Run, RunEvent, Source, SourceChunk


async def load_run_record(session: AsyncSession, workspace_id: str, run_id: str) -> dict | None:
    """None when the Run is gone. Status is carried so callers can refuse unpublished runs."""
    run = await session.scalar(select(Run).where(Run.workspace_id == workspace_id, Run.id == run_id))
    if run is None:
        return None
    scope = (lambda m: (m.workspace_id == workspace_id, m.run_id == run_id))
    responses = (await session.scalars(select(PanelResponse).where(*scope(PanelResponse))
                                       .order_by(PanelResponse.persona_id, PanelResponse.scenario_id,
                                                 PanelResponse.variant))).all()
    # The DB cites responses by row id; the graph and agents name them persona:scenario:variant.
    response_key = {r.id: f"{r.persona_id}:{r.scenario_id}:{r.variant}" for r in responses}
    stats = (await session.scalars(select(PanelStat).where(*scope(PanelStat)).order_by(PanelStat.id))).all()
    claims = (await session.scalars(select(Claim).where(*scope(Claim)).order_by(Claim.id))).all()
    cites = (await session.scalars(select(Citation).where(*scope(Citation)).order_by(Citation.id))).all()
    events = (await session.scalars(select(RunEvent).where(RunEvent.run_id == run_id).order_by(RunEvent.seq))).all()
    by_claim: dict[str, list[dict]] = {}
    for c in cites:
        target = response_key.get(c.target_id) if c.target_kind == "RESPONSE" else c.target_id
        if target is not None:
            by_claim.setdefault(c.claim_id, []).append({"target_kind": c.target_kind, "target_id": target})
    cited = sorted({c.target_id for c in cites if c.target_kind == "CHUNK"})
    sources: dict[str, dict] = {}
    if cited:   # only chunks this run's claims cite, and only from this workspace
        rows = (await session.execute(
            select(SourceChunk.id, SourceChunk.source_id, Source.title)
            .join(Source, (Source.workspace_id == SourceChunk.workspace_id) & (Source.id == SourceChunk.source_id))
            .where(SourceChunk.workspace_id == workspace_id, SourceChunk.id.in_(cited))
            .order_by(SourceChunk.source_id, SourceChunk.id))).all()
        for chunk_id, source_id, title in rows:
            sources.setdefault(source_id, {"source_id": source_id, "title": title, "chunks": []})["chunks"].append(
                {"chunk_id": chunk_id})
    snap, usage = run.study_snapshot or {}, run.usage or {}
    pack = snap.get("pack") or {}
    return {
        "workspace_id": workspace_id, "study_id": run.study_id, "run_id": run_id, "status": run.status,
        "mode": run.mode, "degraded": run.degraded, "seed": run.seed, "version": run.version,
        "persona_pack": f"{pack.get('slug')}@{pack.get('version')}" if pack else "",
        "scenarios": [{"id": s["id"], "label": s.get("label")} for s in snap.get("scenarios", [])],
        "hypotheses": list((run.plan or {}).get("hypotheses") or []),
        "responses": [{"persona_id": r.persona_id, "scenario_id": r.scenario_id, "variant": r.variant,
                       "valid": r.valid, "answers": r.answers} for r in responses],
        "stats": [{"stat_id": s.id, "question_id": s.question_id, "scenario_id": s.scenario_id, "variant": s.variant,
                   "kind": s.kind, "n": s.n, "value": s.value} for s in stats],
        "claims": [{"id": c.id, "type": c.type, "text": c.text, "support": c.support, "section": c.section,
                    "hypothesis_id": c.hypothesis_id, "citations": by_claim.get(c.id, [])} for c in claims],
        "sources": list(sources.values()),
        "verdicts": [],
        "events": [{"seq": e.seq, "type": e.type, "ts": e.ts.isoformat(), "payload": {**(e.payload or {}), "node": e.node}}
                   for e in events],
        "accounting": {"calls": usage.get("calls", 0), "tokens_in": usage.get("tokens_in", 0),
                       "tokens_out": usage.get("tokens_out", 0), "cost_usd": usage.get("cost_usd", 0.0)},
        "finished_at": run.terminal_at.isoformat() if run.terminal_at else None,
    }

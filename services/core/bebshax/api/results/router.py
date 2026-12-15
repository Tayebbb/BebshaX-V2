"""HTTP routes for a Run's results: Brief, Claims, Panel members, responses and statistics."""
from __future__ import annotations

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query
from fastapi.responses import PlainTextResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from bebshax.api.db import get_db_session
from bebshax.api.pagination import parse_limit
from bebshax.api.workspaces import WorkspaceAccess, require_resource_access
from bebshax.data.models.briefs import Citation, Claim
from bebshax.data.models.runs import Run

from . import panel as panel_reads
from .service import (
    brief_markdown, chunk_out, claim_out, decode_offset, get_brief, load_run, not_found, page, run_claims,
    short_id, ts,
)

router = APIRouter(tags=["Results"])
_run_read = require_resource_access(Run, writable=False)
_claim_read = require_resource_access(Claim, writable=False)
Access = Annotated[WorkspaceAccess, Depends(_run_read)]
Session = Annotated[AsyncSession, Depends(get_db_session)]


@router.get("/runs/{id}/brief")
async def get_brief_route(id: str, access: Access, session: Session) -> dict:
    """Return the published Brief with section text, validation plan and contradictions."""
    brief, _ = await get_brief(session, access, id)
    return brief


@router.get("/runs/{id}/brief.md", response_class=PlainTextResponse)
async def get_brief_markdown_route(id: str, access: Access, session: Session) -> PlainTextResponse:
    """Return the published Brief as Markdown, disclaimer and attribution included."""
    brief, context = await get_brief(session, access, id)
    return PlainTextResponse(brief_markdown(brief, context), media_type="text/markdown; charset=utf-8")


@router.get("/runs/{id}/claims")
async def list_claims_route(
    id: str, access: Access, session: Session,
    limit: str | None = Query(default=None), cursor: str | None = Query(default=None),
    type: Literal["EVIDENCE", "SYNTHETIC", "ASSUMPTION"] | None = None,
    support: Literal["SUPPORTED", "PARTIAL", "UNSUPPORTED", "CONTRADICTED"] | None = None,
    robustness: Literal["STABLE", "FRAGILE", "INCONCLUSIVE"] | None = None,
    section: str | None = None,
) -> dict:
    """List a Run's Claims, newest first, filtered by type, support, robustness or section."""
    await load_run(session, access, id)
    rows = [claim_out(c) for c in await run_claims(session, access, id)
            if (type is None or c["type"] == type) and (support is None or c["support"] == support)
            and (robustness is None or c["robustness"] == robustness) and (section is None or c["section"] == section)]
    return page(rows, decode_offset(cursor), parse_limit(limit))


@router.get("/claims/{id}")
async def get_claim_route(
    id: str, access: Annotated[WorkspaceAccess, Depends(_claim_read)], session: Session,
) -> dict:
    """Return one Claim with every Citation resolved to its passage, statistic or response."""
    claim = (await session.execute(select(Claim.__table__).where(
        Claim.workspace_id == access.workspace_id, Claim.id == id))).mappings().one_or_none()
    if claim is None:
        raise not_found()
    run = await load_run(session, access, claim["run_id"])
    raw = next((c.get("citations") or [] for c in (run.get("fake_artifacts") or {}).get("claims", [])
                if c.get("id") == id), [])
    stored = (await session.execute(select(Citation.__table__).where(
        Citation.workspace_id == access.workspace_id, Citation.claim_id == id))).mappings().all()
    raw = raw + [{"target_kind": s["target_kind"], "target_id": s["target_id"], "char_start": s["char_start"],
                  "char_end": s["char_end"]} for s in stored]
    citations = []
    for i, c in enumerate(raw):
        kind, target_id = c["target_kind"], c["target_id"]
        out = {"id": short_id("cit", id, str(i)), "claim_id": id, "created_at": ts(claim["created_at"]),
               "quote": c.get("quote"), "char_start": c.get("char_start"), "char_end": c.get("char_end"),
               "target_kind": kind, "target_id": target_id, "target": None}
        if kind == "CHUNK":
            target = await chunk_out(session, access, target_id)
            out["target"] = target
            if target and out["char_start"] is None and c.get("quote"):
                start = target["text"].find(c["quote"])
                if start >= 0:
                    out["char_start"], out["char_end"] = start, start + len(c["quote"])
            if not target_id.startswith("chk_"):
                continue
        elif kind == "PANEL_STAT":
            out["target"] = panel_reads.find_stat(run, target_id)
        else:
            target = panel_reads.find_response(run, target_id)
            if target is None:
                continue
            out["target_id"], out["target"] = target["id"], target
        citations.append(out)
    return {**claim_out(dict(claim)), "citations": citations}


@router.get("/runs/{id}/panel")
async def list_panel_route(
    id: str, access: Access, session: Session,
    limit: str | None = Query(default=None), cursor: str | None = Query(default=None),
    persona_id: str | None = None,
) -> dict:
    """List the Panel Members selected for a Run, in rank order."""
    run, panel = await panel_reads.panel_state(session, access, id)
    rows = [m for m in panel_reads.members(run, panel) if persona_id is None or m["persona_id"] == persona_id]
    return page(rows, decode_offset(cursor), parse_limit(limit))


@router.get("/runs/{id}/panel/stats")
async def panel_stats_route(id: str, access: Access, session: Session) -> dict:
    """Return the Run's panel statistics and robustness verdicts."""
    return await panel_reads.panel_stats(session, access, id)


@router.get("/runs/{id}/panel/responses")
async def panel_responses_route(
    id: str, access: Access, session: Session,
    limit: str | None = Query(default=None), cursor: str | None = Query(default=None),
    persona_id: str | None = None, scenario_id: str | None = None,
    variant: Literal["BASE", "PARAPHRASE", "REORDER", "ALT_MODEL"] | None = None,
) -> dict:
    """List simulated panel answers, one per persona, scenario, variant and question."""
    run = await load_run(session, access, id)
    rows = [r for r in panel_reads.responses(run)
            if (persona_id is None or r["persona_id"] == persona_id)
            and (scenario_id is None or r["scenario_id"] == scenario_id) and (variant is None or r["variant"] == variant)]
    return page(rows, decode_offset(cursor), parse_limit(limit))

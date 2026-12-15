"""Read models for a Run's published results: Brief, Claims, Panel, statistics and responses.

Claims and Briefs live in their own tables. The panel, its responses and statistics live in the Run's
durable artifacts and step outputs, which is where the worker writes them in every mode.
"""
from __future__ import annotations

import base64
import hashlib
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from bebshax.api.workspaces import WorkspaceAccess
from bebshax.data.models.briefs import Brief, Claim, Contradiction
from bebshax.data.models.runs import Run, RunStep
from bebshax.data.models.sources import SourceChunk
from bebshax.errors import ApiError, validation_error

# The research engine's validation-test vocabulary (C-02 brief_draft) -> the web contract's.
TEST_TYPES = {
    "CUSTOMER_INTERVIEWS": "INTERVIEW", "SURVEY": "INTERVIEW", "LANDING_PAGE_AB": "LANDING_PAGE",
    "PILOT": "PREORDER", "OTHER": "DESK_RESEARCH",
}
ANSWER_KEYS = ("question_id", "likert", "choice", "text", "rationale_short")


def not_found() -> ApiError:
    return ApiError(404, "NOT_FOUND", "Resource not found.")


def ts(value: Any) -> str | None:
    return value.isoformat() if value is not None else None


async def load_run(session: AsyncSession, access: WorkspaceAccess, run_id: str) -> dict:
    row = await access.repository(session).get(Run, id=run_id)
    if row is None:
        raise not_found()
    return dict(row)


async def step_update(session: AsyncSession, access: WorkspaceAccess, run_id: str, key: str) -> dict:
    output = await session.scalar(select(RunStep.output).where(
        RunStep.workspace_id == access.workspace_id, RunStep.run_id == run_id, RunStep.step_key == key))
    if isinstance(output, dict) and isinstance(output.get("update"), dict):
        return output["update"]
    return {}


def _record(run: dict) -> dict:
    return {"run_id": run["id"], "workspace_id": run["workspace_id"], "created_at": ts(run["created_at"])}


def short_id(prefix: str, *parts: str) -> str:
    return f"{prefix}_" + hashlib.sha1("|".join(parts).encode("utf-8")).hexdigest()[:20]


def response_id(run_id: str, persona_id: str, scenario_id: str, variant: str, question_id: str) -> str:
    return short_id("resp", run_id, persona_id, scenario_id, variant, question_id)


def encode_offset(offset: int) -> str:
    return base64.urlsafe_b64encode(f"o:{offset}".encode()).decode().rstrip("=")


def decode_offset(cursor: str | None) -> int:
    if not cursor:
        return 0
    try:
        raw = base64.urlsafe_b64decode(cursor + "=" * (-len(cursor) % 4)).decode()
        prefix, _, value = raw.partition(":")
        if prefix != "o" or not value.isdigit():
            raise ValueError
        return int(value)
    except ValueError:
        raise validation_error("query.cursor", "invalid", "Cursor is invalid.") from None


def page(items: list[dict], offset: int, limit: int) -> dict:
    chunk = items[offset:offset + limit]
    more = offset + limit < len(items)
    return {"items": chunk, "next_cursor": encode_offset(offset + limit) if more else None}


# ---------------- Claims and Brief ----------------

def claim_out(row: dict) -> dict:
    return {
        "id": row["id"], "run_id": row["run_id"], "workspace_id": row["workspace_id"],
        "created_at": ts(row["created_at"]), "type": row["type"], "section": row["section"],
        "hypothesis_id": row.get("hypothesis_id"), "text": row["text"], "support": row["support"],
        "robustness": row.get("robustness"), "node": row["node"],
    }


async def run_claims(session: AsyncSession, access: WorkspaceAccess, run_id: str) -> list[dict]:
    rows = (await session.execute(
        select(Claim.__table__).where(Claim.workspace_id == access.workspace_id, Claim.run_id == run_id)
        .order_by(Claim.created_at.desc(), Claim.id.desc())
    )).mappings().all()
    return [dict(r) for r in rows]


async def get_brief(session: AsyncSession, access: WorkspaceAccess, run_id: str) -> tuple[dict, dict]:
    run = await load_run(session, access, run_id)
    brief = (await session.execute(select(Brief.__table__).where(
        Brief.workspace_id == access.workspace_id, Brief.run_id == run_id))).mappings().one_or_none()
    if brief is None:
        raise not_found()
    claims = {c["id"]: c for c in await run_claims(session, access, run_id)}
    sections = []
    for section in brief["sections"]:
        ids = [cid for cid in section.get("claim_ids", []) if cid in claims]
        text = section.get("text") or " ".join(claims[cid]["text"].rstrip(". ") + "." for cid in ids)
        sections.append({"key": section["key"], "claim_ids": ids, "text": text})
    contradictions = (await session.execute(select(Contradiction.__table__).where(
        Contradiction.workspace_id == access.workspace_id, Contradiction.run_id == run_id))).mappings().all()
    out = {
        **_record(run), "id": brief["id"], "study_id": brief["study_id"], "created_at": ts(brief["created_at"]),
        "sections": sections,
        "validation_plan": [
            {"claim_id": v["claim_id"], "test_type": TEST_TYPES.get(v["test_type"], v["test_type"]),
             "description": v["description"]}
            for v in brief["validation_plan"] if v.get("claim_id") in claims
        ],
        "claim_counts": brief["claim_counts"], "withheld_claims_count": brief["withheld_claims_count"],
        "disclaimer": brief["disclaimer"], "attribution": brief["attribution"],
        "published_at": ts(brief["published_at"]),
        "contradictions": [
            {**_record(run), "id": c["id"], "created_at": ts(c["created_at"]), "claim_a_id": c["claim_a_id"],
             "claim_b_id": c["claim_b_id"], "explanation": c["explanation"]} for c in contradictions
        ],
    }
    return out, {"run": run, "claims": claims}


def brief_markdown(brief: dict, context: dict) -> str:
    run, claims = context["run"], context["claims"]
    title = (run.get("study_snapshot") or {}).get("title") or "Decision brief"
    lines = [f"# {title}", "", f"> **{brief['disclaimer']}**", ""]
    for section in brief["sections"]:
        lines += [f"## {section['key'].replace('_', ' ').title()}", ""]
        for cid in section["claim_ids"]:
            c = claims[cid]
            lines.append(f"- [{c['type']} · {c['support']}] {c['text']} (`{cid}`)")
        lines.append("")
    if brief["validation_plan"]:
        lines += ["## Validation plan", ""]
        lines += [f"- {v['test_type'].replace('_', ' ').title()}: {v['description']} (`{v['claim_id']}`)"
                  for v in brief["validation_plan"]]
        lines.append("")
    lines += ["---", "", f"Attribution: {brief['attribution']}", f"Published: {brief['published_at']}", ""]
    return "\n".join(lines)


async def chunk_out(session: AsyncSession, access: WorkspaceAccess, chunk_id: str) -> dict | None:
    row = (await session.execute(select(SourceChunk.__table__).where(
        SourceChunk.workspace_id == access.workspace_id, SourceChunk.id == chunk_id))).mappings().one_or_none()
    if row is None:
        return None
    return {"id": row["id"], "source_id": row["source_id"], "workspace_id": row["workspace_id"],
            "ordinal": row["ordinal"], "text": row["text"], "char_start": row["char_start"],
            "char_end": row["char_end"], "created_at": ts(row["created_at"])}

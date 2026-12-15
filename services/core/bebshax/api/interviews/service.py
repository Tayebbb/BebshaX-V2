"""Simulated persona interviews on a published Run (AI-10, FR-15).

The persona reply comes from a ``PersonaResponder`` injected by the app (``bebshax.jobs.interview_reply``),
because the API layer may not import agents or llm. Every reply is SYNTHETIC, carries a drift flag, and
is stored with the founder's question.
"""
from __future__ import annotations

from typing import Any, Protocol

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from bebshax.api.db import transaction
from bebshax.api.results.panel import panel_state
from bebshax.api.results.service import not_found, ts
from bebshax.api.workspaces import WorkspaceAccess
from bebshax.data.models.interviews import Interview, InterviewTurn
from bebshax.errors import ApiError


class PersonaResponder(Protocol):
    async def __call__(self, *, run: dict[str, Any], card: dict[str, Any], persona_id: str, interview_id: str,
                       probe: str,
                       history: list[dict[str, Any]], question: str) -> dict[str, Any]: ...


def interview_out(run: dict, row: dict) -> dict:
    return {"run_id": run["id"], "workspace_id": run["workspace_id"], "created_at": ts(row["created_at"]),
            "id": row["id"], "persona_id": row["persona_id"], "probe": row["probe"]}


def turn_out(run: dict, row: dict) -> dict:
    return {"run_id": run["id"], "workspace_id": run["workspace_id"], "created_at": ts(row["created_at"]),
            "id": row["id"], "interview_id": row["interview_id"], "ordinal": row["ordinal"], "role": row["role"],
            "type": "SYNTHETIC", "text": row["text"], "drift_flag": row["drift_flag"], "model_call_id": None}


async def create_interview(session: AsyncSession, access: WorkspaceAccess, run_id: str, persona_id: str,
                           probe: str) -> dict:
    run, panel = await panel_state(session, access, run_id)
    if run["status"] != "PUBLISHED":
        raise ApiError(409, "INVALID_STATE", "Interviews open once the Run has published its Brief.")
    if persona_id not in (panel.get("cards") or {}):
        raise not_found()
    async with transaction(session):
        row = (await session.execute(
            Interview.__table__.insert()
            .values(workspace_id=access.workspace_id, run_id=run_id, persona_id=persona_id, probe=probe)
            .returning(*Interview.__table__.c)
        )).mappings().one()
    return interview_out(run, dict(row))


async def ask(session: AsyncSession, access: WorkspaceAccess, interview_id: str, question: str,
              responder: PersonaResponder) -> dict:
    interview = (await session.execute(select(Interview.__table__).where(
        Interview.workspace_id == access.workspace_id, Interview.id == interview_id))).mappings().one_or_none()
    if interview is None:
        raise not_found()
    run, panel = await panel_state(session, access, interview["run_id"])
    turns = (await session.execute(select(InterviewTurn.__table__).where(
        InterviewTurn.interview_id == interview_id).order_by(InterviewTurn.ordinal, InterviewTurn.role.desc())
    )).mappings().all()
    questions = {t["ordinal"]: t["text"] for t in turns if t["role"] == "USER"}
    history = [{"ordinal": t["ordinal"], "question": questions.get(t["ordinal"], ""), "text": t["text"],
                "stated_facts": t["stated_facts"]} for t in turns if t["role"] == "PERSONA"]
    card = panel["cards"][interview["persona_id"]]
    out = await responder(run=dict(run), card=card, persona_id=interview["persona_id"], interview_id=interview_id, probe=interview["probe"],
                          history=history, question=question)
    stated = out["stated_facts"]
    async with transaction(session):
        await session.execute(InterviewTurn.__table__.insert().values(
            workspace_id=access.workspace_id, interview_id=interview_id, ordinal=out["ordinal"], role="USER",
            text=question))
        row = (await session.execute(
            InterviewTurn.__table__.insert().values(
                workspace_id=access.workspace_id, interview_id=interview_id, ordinal=out["ordinal"],
                role="PERSONA", text=out["text"], drift_flag=out["drift_flag"], stated_facts=stated,
                created_at=func.clock_timestamp())
            .returning(*InterviewTurn.__table__.c)
        )).mappings().one()
    return turn_out(run, dict(row))

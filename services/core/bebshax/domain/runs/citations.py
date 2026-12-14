"""Postgres citation resolution for a Run (BE-07, `resolve_citation` tool contract).

Every lookup is scoped to the caller's workspace and Run:
- CHUNK: the chunk must be one the Run may cite (same eligibility as evidence search: pinned by the Run's
  study snapshot, READY, inside retention, same workspace). Text and offsets come from Postgres.
  An optional quote must appear in the chunk (case- and whitespace-insensitive) or the result is QUOTE_MISMATCH.
- PANEL_STAT: a stored panel statistic of this Run.
- RESPONSE: `persona_id:scenario_id:variant` of a stored, valid panel response of this Run.
Anything outside the scope reports NOT_FOUND, never a different error, so ids cannot be probed.
"""
from __future__ import annotations

import re

from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from bebshax.data.models import PanelResponse, PanelStat
from bebshax.domain.sources.search import PostgresEvidenceSearch
from bebshax.tools.registry import Scope

_NOT_FOUND = {"resolved": False, "reason": "NOT_FOUND"}
_SPACE = re.compile(r"\s+")


def _norm(text: str) -> str:
    return _SPACE.sub(" ", text).strip().casefold()


def quote_matches(quote: str | None, text: str) -> bool:
    return not quote or not quote.strip() or _norm(quote) in _norm(text)


class PostgresCitationResolver:
    """Implements the ToolRegistry `resolve_citation` interface."""

    def __init__(self, sessions: async_sessionmaker[AsyncSession]):
        self._sessions = sessions
        self._chunks = PostgresEvidenceSearch(sessions)

    async def __call__(self, args: dict, scope: Scope) -> dict:
        kind, target = args["target_kind"], args["target_id"]
        try:
            if kind == "CHUNK":
                return await self._chunk(target, args.get("quote"), scope)
            if kind == "PANEL_STAT":
                return await self._stat(target, scope)
            if kind == "RESPONSE":
                return await self._response(target, scope)
        except SQLAlchemyError:
            raise RuntimeError("Could not resolve the citation.") from None
        return _NOT_FOUND

    async def _chunk(self, chunk_id: str, quote: str | None, scope: Scope) -> dict:
        row = (await self._chunks.resolve(scope, [chunk_id])).get(chunk_id)
        if row is None:
            return _NOT_FOUND
        if not quote_matches(quote, row["text"]):
            return {"resolved": False, "reason": "QUOTE_MISMATCH"}
        return {"resolved": True, "text": row["text"], "char_start": row["char_start"], "char_end": row["char_end"]}

    async def _stat(self, stat_id: str, scope: Scope) -> dict:
        async with self._sessions() as session:
            s = await session.scalar(select(PanelStat).where(
                PanelStat.workspace_id == scope.workspace_id, PanelStat.run_id == scope.run_id, PanelStat.id == stat_id))
        if s is None:
            return _NOT_FOUND
        return {"resolved": True, "stat": {"stat_id": s.id, "question_id": s.question_id, "scenario_id": s.scenario_id,
                                           "variant": s.variant, "kind": s.kind, "n": s.n, "value": s.value}}

    async def _response(self, target: str, scope: Scope) -> dict:
        parts = target.split(":")
        if len(parts) != 3:
            return _NOT_FOUND
        persona, scenario, variant = parts
        async with self._sessions() as session:
            found = await session.scalar(select(PanelResponse.id).where(
                PanelResponse.workspace_id == scope.workspace_id, PanelResponse.run_id == scope.run_id,
                PanelResponse.persona_id == persona, PanelResponse.scenario_id == scenario,
                PanelResponse.variant == variant, PanelResponse.valid.is_(True)))
        return {"resolved": True} if found else _NOT_FOUND

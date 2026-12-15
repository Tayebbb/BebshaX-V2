"""LIVE tool wiring: real evidence search, real personas, real statistics, durable citations."""

from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from bebshax.domain.runs.citations import PostgresCitationResolver
from bebshax.domain.sources.embedding import configured_evidence_embeddings
from bebshax.domain.sources.search import PostgresEvidenceSearch
from bebshax.llm import Gateway, RunContext, from_env
from bebshax.llm.providers.gemini import GeminiProvider
from bebshax.ml.persona_select import LivePersonaSelector
from bebshax.ml.tools import PanelStatsTools
from bebshax.tools.fakes import FakeTools
from bebshax.tools.registry import Scope, ToolRegistry

LIVE_DISCLAIMER = (
    "Simulation — not real customers. Synthetic panel answers come from AI personas built on "
    "census-grounded synthetic profiles; they stress-test a decision and do not measure real demand."
)

_gateway: Gateway | None = None


def build_live_gateway() -> Gateway:
    """One process-wide Gemini gateway, so rate limits and circuit breakers are shared by every run."""
    global _gateway
    if _gateway is None:
        _gateway = Gateway(from_env(), {"gemini": GeminiProvider()})
    return _gateway


class _CitationResolver:
    """Source chunks resolve against PostgreSQL; panel statistics and responses against the run's artifacts."""

    def __init__(self, sessions: async_sessionmaker[AsyncSession], data: Any):
        self._chunks = PostgresCitationResolver(sessions)
        self._artifacts = FakeTools(data)

    async def __call__(self, args: dict, scope: Scope) -> dict:
        if args["target_kind"] == "CHUNK":
            return await self._chunks(args, scope)
        return await self._artifacts.resolve_citation(args, scope)


def build_live_tools(
    sessions: async_sessionmaker[AsyncSession],
    data: Any,
    *,
    slug: str,
    ctx: RunContext,
) -> ToolRegistry:
    registry = FakeTools(data).registry()
    registry.impls.update(PanelStatsTools(data).impls())
    registry.impls["search_evidence"] = PostgresEvidenceSearch(
        sessions,
        embeddings=configured_evidence_embeddings(),
        run_context=ctx,
    )
    registry.impls["resolve_citation"] = _CitationResolver(sessions, data)
    registry.impls["select_personas"] = LivePersonaSelector(slug)
    return registry


def pack_attribution(pack_manifest: dict | None) -> str:
    manifest = pack_manifest or {}
    base = manifest.get("attribution") or "Synthetic personas."
    notice = manifest.get("modification_notice")
    return f"{base} {notice}".strip() if notice else base

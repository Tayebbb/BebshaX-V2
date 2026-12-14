"""The shared evidence embedding space and its gateway boundary."""
from __future__ import annotations

import asyncio
import math
import os

from sqlalchemy import or_

from bebshax.data.models import SourceChunk
from bebshax.llm import Budget, Gateway, Mode, ProviderError, Route, RunContext, Tier, from_env
from bebshax.llm.providers.gemini import GeminiProvider
from bebshax.llm.types import EmbedResult, FailureKind, GatewayError

EMBEDDING_ROUTE = Route("gemini", "gemini-embedding-2")
EMBEDDING_DIMENSIONS = 768
EMBEDDING_SPACE = "gemini-embedding-2:768"
EMBEDDING_BATCH_SIZE = 32


def missing_embedding():
    return or_(
        SourceChunk.embedding.is_(None),
        SourceChunk.embedding_space.is_distinct_from(EMBEDDING_SPACE),
    )


class EvidenceEmbeddings:
    def __init__(self, gateway: Gateway):
        self._gateway = gateway

    async def query(self, query: str, context: RunContext) -> list[float] | None:
        # Reserve time within the registry timeout for the full-text fallback.
        try:
            async with asyncio.timeout(6):
                return (await self._embed([query], context, "evidence_query_embed@1"))[0]
        except (GatewayError, LookupError, TimeoutError):
            return None

    async def index(self, texts: list[str]) -> list[list[float]]:
        context = RunContext(None, Mode.LIVE, Budget(max_calls=3, max_tokens=100_000))
        try:
            return await self._embed(texts, context, "source_chunk_embed@1")
        except (GatewayError, LookupError):
            raise RuntimeError("Source embeddings unavailable.") from None

    async def _embed(self, texts: list[str], context: RunContext, prompt_id: str) -> list[list[float]]:
        result = await self._gateway.embed(
            texts, context, prompt_id=prompt_id, required_route=EMBEDDING_ROUTE,
            validate=lambda result: _validate(result, len(texts)),
        )
        return [_normalize(vector) for vector in result.vectors]


def _normalize(vector: list[float]) -> list[float]:
    # Cosine ranks are invariant to scale. Normalize before conversion to pgvector's float32.
    scale = max(abs(value) for value in vector)
    scaled = [value / scale for value in vector]
    norm = math.hypot(*scaled)
    return [value / norm for value in scaled]


def _validate(result: EmbedResult, count: int) -> None:
    if len(result.vectors) != count or any(
        len(vector) != EMBEDDING_DIMENSIONS
        or not all(math.isfinite(value) for value in vector)
        or not any(vector)
        for vector in result.vectors
    ):
        raise ProviderError(FailureKind.INVALID_OUTPUT, "Evidence embeddings are invalid.")


def configured_evidence_embeddings(**gateway_options) -> EvidenceEmbeddings | None:
    """Opt in only after the compatible LIVE route has been verified."""
    if os.environ.get("EVIDENCE_EMBEDDINGS_ENABLED", "").strip().lower() not in {"1", "yes", "true"}:
        return None
    config = from_env()
    if not os.environ.get("GEMINI_API_KEY") or EMBEDDING_ROUTE not in config.routes.get((Mode.LIVE, Tier.EMBED), ()):
        return None
    return EvidenceEmbeddings(Gateway(config, {"gemini": GeminiProvider()}, **gateway_options))

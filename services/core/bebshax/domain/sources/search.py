"""PostgreSQL full-text search over a Run's pinned Sources."""
from __future__ import annotations

from sqlalchemy import Interval, and_, func, literal, literal_column, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from bebshax.data.models import Run, Source, SourceChunk
from bebshax.tools.registry import Scope

from .retention import SOURCE_RETENTION


class PostgresEvidenceSearch:
    """Implement the ToolRegistry search_evidence interface."""

    def __init__(self, sessions: async_sessionmaker[AsyncSession]):
        self._sessions = sessions

    async def __call__(self, args: dict, scope: Scope) -> dict:
        pins = Run.study_snapshot["ready_source_ids"]
        terms = func.plainto_tsquery(literal_column("'simple'::regconfig"), args["query"])
        score = func.ts_rank(SourceChunk.tsv, terms)
        statement = (
            select(
                SourceChunk.id.label("chunk_id"),
                SourceChunk.source_id,
                Source.title.label("source_title"),
                SourceChunk.text,
                SourceChunk.char_start,
                SourceChunk.char_end,
                score.label("score"),
            )
            .select_from(Run)
            .join(Source, and_(Source.workspace_id == Run.workspace_id, Source.study_id == Run.study_id))
            .join(
                SourceChunk,
                and_(SourceChunk.workspace_id == Source.workspace_id, SourceChunk.source_id == Source.id),
            )
            .where(
                Run.id == scope.run_id,
                Run.workspace_id == scope.workspace_id,
                func.jsonb_typeof(pins) == "array",
                pins.bool_op("?")(Source.id),
                Source.status == "READY",
                Source.created_at > func.statement_timestamp() - literal(SOURCE_RETENTION, type_=Interval()),
                SourceChunk.tsv.bool_op("@@")(terms),
            )
            .order_by(score.desc(), SourceChunk.id.desc())
            .limit(args.get("k", 8))
        )
        if "source_ids" in args:
            statement = statement.where(Source.id.in_(args["source_ids"]))

        async with self._sessions() as session:
            result = await session.execute(statement)
            return {"hits": [dict(hit) for hit in result.mappings()]}

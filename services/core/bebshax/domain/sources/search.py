"""PostgreSQL evidence search over a Run's pinned Sources."""
from __future__ import annotations

from collections.abc import Callable

from sqlalchemy import Interval, and_, func, literal, literal_column, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from bebshax.data.models import Run, Source, SourceChunk
from bebshax.llm import RunContext
from bebshax.tools.registry import Scope

from .embedding import EvidenceEmbeddings, missing_embedding
from .policy import SOURCE_RETENTION

_RRF_CONSTANT = 60.0


def _eligible(args: dict, scope: Scope):
    pins = Run.study_snapshot["ready_source_ids"]
    statement = (
        select(
            SourceChunk.id.label("chunk_id"),
            SourceChunk.source_id,
            Source.title.label("source_title"),
            SourceChunk.text,
            SourceChunk.char_start,
            SourceChunk.char_end,
        )
        .select_from(Run)
        .join(Source, and_(Source.workspace_id == Run.workspace_id, Source.study_id == Run.study_id))
        .join(SourceChunk, and_(SourceChunk.workspace_id == Source.workspace_id, SourceChunk.source_id == Source.id))
        .where(
            Run.id == scope.run_id,
            Run.workspace_id == scope.workspace_id,
            func.jsonb_typeof(pins) == "array",
            pins.bool_op("?")(Source.id),
            Source.status == "READY",
            Source.created_at > func.statement_timestamp() - literal(SOURCE_RETENTION, type_=Interval()),
        )
    )
    if "source_ids" in args:
        statement = statement.where(Source.id.in_(args["source_ids"]))
    return statement


def _hybrid(eligible, terms, vector: list[float], limit: int):
    corpus = eligible.add_columns(
        SourceChunk.tsv, SourceChunk.embedding, missing_embedding().label("missing"),
    ).cte("evidence_corpus")
    text_rank = (
        select(corpus.c.chunk_id, func.row_number().over(
            order_by=(func.ts_rank(corpus.c.tsv, terms).desc(), corpus.c.chunk_id.desc()),
        ).label("rank"))
        .where(corpus.c.tsv.bool_op("@@")(terms))
        .cte("text_rank")
    )
    vector_rank = select(corpus.c.chunk_id, func.row_number().over(
        order_by=(corpus.c.embedding.cosine_distance(vector), corpus.c.chunk_id.desc()),
    ).label("rank")).cte("vector_rank")
    score = (1 / (_RRF_CONSTANT + vector_rank.c.rank)
             + func.coalesce(1 / (_RRF_CONSTANT + text_rank.c.rank), 0)).label("score")
    return (
        select(*(corpus.c[column.key] for column in eligible.selected_columns), score)
        .join(vector_rank, vector_rank.c.chunk_id == corpus.c.chunk_id)
        .outerjoin(text_rank, text_rank.c.chunk_id == corpus.c.chunk_id)
        .where(~select(corpus.c.chunk_id).where(corpus.c.missing).correlate(None).exists())
        .order_by(score.desc(), corpus.c.chunk_id.desc())
        .limit(limit)
    )


class PostgresEvidenceSearch:
    """Implement the ToolRegistry search_evidence interface."""

    def __init__(
        self, sessions: async_sessionmaker[AsyncSession], *, embeddings: EvidenceEmbeddings | None = None,
        run_context: RunContext | None = None, on_ranking: Callable[[str], None] | None = None,
    ):
        self._sessions = sessions
        self._embeddings = embeddings
        self._run_context = run_context
        self._on_ranking = on_ranking

    async def __call__(self, args: dict, scope: Scope) -> dict:
        query = args["query"]
        if "\x00" in query:
            return {"hits": []}
        try:
            query.encode("utf-8")
        except UnicodeEncodeError:
            return {"hits": []}

        try:
            return await self._search(args, scope)
        except SQLAlchemyError:
            # Database errors may include the query in their bound parameters.
            raise RuntimeError("Could not search Source evidence.") from None

    async def _search(self, args: dict, scope: Scope) -> dict:
        eligible = _eligible(args, scope)
        terms = func.plainto_tsquery(literal_column("'simple'::regconfig"), args["query"])
        limit = args.get("k", 8)

        if self._embeddings is not None and self._run_context is not None and self._run_context.run_id == scope.run_id:
            async with self._sessions() as session:
                corpus = eligible.with_only_columns(missing_embedding().label("missing")).subquery()
                ready = await session.scalar(select((func.count() > 0) & ~func.bool_or(corpus.c.missing)).select_from(corpus))
            if ready:
                vector = await self._embeddings.query(args["query"], self._run_context)
                if vector is not None:
                    async with self._sessions() as session:
                        hybrid = (await session.execute(_hybrid(eligible, terms, vector, limit))).mappings().all()
                    if hybrid:
                        if self._on_ranking is not None:
                            self._on_ranking("hybrid")
                        return {"hits": [dict(hit) for hit in hybrid]}

        score = func.ts_rank(SourceChunk.tsv, terms).label("score")
        baseline = (
            eligible.add_columns(score)
            .where(SourceChunk.tsv.bool_op("@@")(terms))
            .order_by(score.desc(), SourceChunk.id.desc())
            .limit(limit)
        )
        async with self._sessions() as session:
            result = await session.execute(baseline)
            if self._on_ranking is not None:
                self._on_ranking("full_text")
            return {"hits": [dict(hit) for hit in result.mappings()]}

    async def resolve(self, scope: Scope, chunk_ids: list[str]) -> dict[str, dict]:
        """Authoritative text for chunk ids, under the same eligibility as search (graph candidates, AX-BE-03)."""
        if not chunk_ids:
            return {}
        statement = _eligible({}, scope).where(SourceChunk.id.in_(chunk_ids))
        try:
            async with self._sessions() as session:
                rows = (await session.execute(statement)).mappings().all()
        except SQLAlchemyError:
            raise RuntimeError("Could not resolve Source evidence.") from None
        return {row["chunk_id"]: dict(row) for row in rows}


def graph_assisted(search: PostgresEvidenceSearch, graph):
    """Wrap Postgres search with graph-assisted retrieval (AX-AI-02). `graph` None keeps the baseline."""
    from bebshax.graph.retrieval import GraphAssistedSearch

    last = {"method": "LEXICAL"}
    prior = search._on_ranking

    def note(kind: str) -> None:
        last["method"] = "HYBRID" if kind == "hybrid" else "LEXICAL"
        if prior is not None:
            prior(kind)

    search._on_ranking = note
    return GraphAssistedSearch(base=search, resolve=search.resolve, graph=graph, base_method=lambda: last["method"])

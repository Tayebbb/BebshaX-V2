"""Exercise Source Chunk vector storage on fresh and upgraded PostgreSQL databases."""

import asyncio

from alembic import command
from alembic.script import ScriptDirectory
import psycopg
from psycopg.errors import DataException
import pytest
from sqlalchemy import insert, select
from sqlalchemy.ext.asyncio import async_sessionmaker

from bebshax.data.database import create_engine
from bebshax.data.models import Source, SourceChunk, Study, Workspace
from bebshax.data.repository import WorkspaceRepository

BASELINE = "0001_baseline"
VECTOR_REVISION = "0002_source_chunk_embedding"


def _vector_schema(conn):
    column = conn.execute(
        """
        SELECT format_type(atttypid, atttypmod), attnotnull
        FROM pg_attribute
        WHERE attrelid = 'source_chunk'::regclass AND attname = 'embedding' AND NOT attisdropped
        """
    ).fetchone()
    index = conn.execute(
        """
        SELECT am.amname, opc.opcname, a.attname
        FROM pg_index AS i
        JOIN pg_class AS c ON c.oid = i.indexrelid
        JOIN pg_am AS am ON am.oid = c.relam
        JOIN pg_opclass AS opc ON opc.oid = i.indclass[0]
        JOIN pg_attribute AS a ON a.attrelid = i.indrelid AND a.attnum = i.indkey[0]
        WHERE i.indrelid = 'source_chunk'::regclass AND c.relname = 'ix_source_chunk_embedding'
          AND i.indnatts = 1 AND i.indisvalid
        """
    ).fetchone()
    return column, index


def _assert_vector_schema(conn, expected_revision: str):
    assert conn.execute("SELECT version_num FROM alembic_version").fetchone() == (expected_revision,)
    assert conn.execute("SELECT 1 FROM pg_extension WHERE extname = 'vector'").fetchone() == (1,)
    assert _vector_schema(conn) == (("vector(768)", False), ("hnsw", "vector_cosine_ops", "embedding"))


def test_vector_schema_on_fresh_database(disposable_database, alembic_config):
    head_revision = ScriptDirectory.from_config(alembic_config).get_current_head()
    command.upgrade(alembic_config, "head")
    with psycopg.connect(disposable_database) as conn:
        _assert_vector_schema(conn, head_revision)
    command.check(alembic_config)

    async def exercise():
        query_vector = [1.0, *([0.0] * 767)]
        orthogonal_vector = [0.0, 1.0, *([0.0] * 766)]
        engine = create_engine()
        try:
            async with async_sessionmaker(engine).begin() as session:
                workspace_id = await session.scalar(
                    insert(Workspace).values(kind="DEMO", name="Demo").returning(Workspace.id)
                )
                repo = WorkspaceRepository(session, workspace_id)
                study = await repo.add(Study, title="Study", decision_question="Should we launch this product?", market={})
                source = await repo.add(Source, study_id=study["id"], kind="FILE", title="Evidence")
                for ordinal, (chunk_text, embedding) in enumerate(
                    (("বাজার", query_vector), ("evidence", orthogonal_vector))
                ):
                    await repo.add(SourceChunk, source_id=source["id"], ordinal=ordinal, text=chunk_text,
                                   char_start=0, char_end=len(chunk_text), embedding=embedding)
                closest = (await session.execute(
                    select(SourceChunk.text, SourceChunk.embedding)
                    .where(SourceChunk.workspace_id == workspace_id)
                    .order_by(SourceChunk.embedding.cosine_distance(query_vector))
                    .limit(1)
                )).one()
                assert closest.text == "বাজার"
                assert list(closest.embedding) == query_vector
        finally:
            await engine.dispose()

    asyncio.run(exercise())


def test_vector_upgrade_and_downgrade_preserve_source_chunks(disposable_database, alembic_config):
    command.upgrade(alembic_config, BASELINE)
    with psycopg.connect(disposable_database) as conn:
        workspace_id, = conn.execute("INSERT INTO workspace (kind, name) VALUES ('DEMO', 'Demo') RETURNING id").fetchone()
        study_id, = conn.execute(
            """
            INSERT INTO study (workspace_id, title, decision_question, market)
            VALUES (%s, 'Study', 'Should we launch this product?', '{}') RETURNING id
            """,
            (workspace_id,),
        ).fetchone()
        source_id, = conn.execute(
            "INSERT INTO source (workspace_id, study_id, kind, title) VALUES (%s, %s, 'FILE', 'Evidence') RETURNING id",
            (workspace_id, study_id),
        ).fetchone()
        for ordinal, chunk_text in enumerate(("বাজার", "evidence")):
            conn.execute(
                """
                INSERT INTO source_chunk (workspace_id, source_id, ordinal, text, char_start, char_end)
                VALUES (%s, %s, %s, %s, 0, %s)
                """,
                (workspace_id, source_id, ordinal, chunk_text, len(chunk_text)),
            )
        original_chunks = conn.execute("SELECT * FROM source_chunk ORDER BY ordinal").fetchall()

    head_revision = ScriptDirectory.from_config(alembic_config).get_current_head()
    command.upgrade(alembic_config, "head")
    with psycopg.connect(disposable_database) as conn:
        _assert_vector_schema(conn, head_revision)
        assert conn.execute("SELECT * FROM source_chunk ORDER BY ordinal").fetchall() == [
            (*chunk, None, None) for chunk in original_chunks
        ]
        with pytest.raises(DataException, match="expected 768 dimensions"), conn.transaction():
            conn.execute("UPDATE source_chunk SET embedding = '[1,2,3]' WHERE ordinal = 0")

    command.downgrade(alembic_config, BASELINE)
    with psycopg.connect(disposable_database) as conn:
        assert conn.execute("SELECT version_num FROM alembic_version").fetchone() == (BASELINE,)
        assert _vector_schema(conn) == (None, None)
        assert conn.execute("SELECT * FROM source_chunk ORDER BY ordinal").fetchall() == original_chunks

    command.upgrade(alembic_config, "head")
    with psycopg.connect(disposable_database) as conn:
        _assert_vector_schema(conn, head_revision)
        assert conn.execute("SELECT * FROM source_chunk ORDER BY ordinal").fetchall() == [
            (*chunk, None, None) for chunk in original_chunks
        ]

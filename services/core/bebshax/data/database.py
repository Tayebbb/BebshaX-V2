"""Create PostgreSQL connections with the shared application DSN."""

import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from sqlalchemy.engine import URL, make_url
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, create_async_engine


def database_url(dsn: str | None = None) -> URL:
    value = (os.environ.get("DATABASE_URL", "") if dsn is None else dsn).strip()
    if not value:
        raise ValueError("DATABASE_URL is required")
    url = make_url(value)
    if url.drivername not in {"postgresql", "postgres", "postgresql+psycopg"}:
        raise ValueError("DATABASE_URL must use PostgreSQL with psycopg")
    return url.set(drivername="postgresql+psycopg")


def create_engine(dsn: str | None = None) -> AsyncEngine:
    return create_async_engine(database_url(dsn), pool_pre_ping=True)


@asynccontextmanager
async def transaction(session: AsyncSession) -> AsyncIterator[None]:
    """Execute a block inside a transaction (or savepoint) and commit on success."""
    tx = session.begin_nested() if session.in_transaction() else session.begin()
    async with tx:
        yield
    if session.in_transaction():
        await session.commit()

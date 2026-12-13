"""Create PostgreSQL connections with the shared application DSN."""

import os

from sqlalchemy.engine import URL, make_url
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine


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

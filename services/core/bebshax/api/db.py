"""Database session dependency for API routes."""
from __future__ import annotations

from collections.abc import AsyncIterator

from fastapi import Request
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from bebshax.api.errors import ApiError
from bebshax.data.database import transaction as transaction


def get_session_factory(request: Request) -> async_sessionmaker[AsyncSession]:
    """Return the app-scoped async_sessionmaker or fail with 503 UNAVAILABLE."""
    factory = getattr(request.app.state, "session_factory", None)
    if factory is None:
        raise ApiError(
            503,
            "UNAVAILABLE",
            "Database is not configured.",
            details=[{"field": "database", "issue": "not_configured"}],
        )
    return factory


async def get_db_session(request: Request) -> AsyncIterator[AsyncSession]:
    """Yield an AsyncSession for a single request."""
    factory = get_session_factory(request)
    async with factory() as session:
        yield session

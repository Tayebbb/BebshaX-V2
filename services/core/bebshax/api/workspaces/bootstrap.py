"""Idempotent bootstrap for the shared ownerless DEMO Workspace.

Run as a CLI after application migrations:
    DATABASE_URL=... python -m bebshax.api.workspaces.bootstrap
"""
from __future__ import annotations

import asyncio
from dataclasses import dataclass
import logging
import os
import sys
from typing import Literal

from sqlalchemy import select, text
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from bebshax.data.database import create_engine
from bebshax.data.models.studies import Workspace

DEFAULT_DEMO_WORKSPACE_NAME = "Demo Workspace"

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class DemoWorkspace:
    """Metadata for the environment's shared ownerless DEMO Workspace."""

    id: str
    name: str
    kind: Literal["DEMO"] = "DEMO"


async def ensure_demo_workspace(
    session: AsyncSession,
    *,
    name: str = DEFAULT_DEMO_WORKSPACE_NAME,
) -> DemoWorkspace:
    """Idempotently create or return the environment's single ownerless DEMO Workspace."""
    clean_name = name.strip()[:120]
    if not clean_name:
        raise ValueError("DEMO workspace name must not be blank.")

    insert_stmt = (
        pg_insert(Workspace)
        .values(owner_user_id=None, kind="DEMO", name=clean_name)
        .on_conflict_do_nothing(
            index_elements=[Workspace.kind],
            index_where=text("kind = 'DEMO'"),
        )
        .returning(Workspace.id, Workspace.name)
    )
    row = (await session.execute(insert_stmt)).mappings().one_or_none()
    if row is None:
        select_stmt = select(Workspace.id, Workspace.name).where(Workspace.kind == "DEMO")
        row = (await session.execute(select_stmt)).mappings().one()

    return DemoWorkspace(id=row["id"], name=row["name"])


async def bootstrap_demo_workspace(
    dsn: str | None = None,
    *,
    name: str = DEFAULT_DEMO_WORKSPACE_NAME,
) -> DemoWorkspace:
    """Connect to the configured database and ensure the DEMO Workspace exists."""
    engine = create_engine(dsn)
    try:
        sessions = async_sessionmaker(engine, expire_on_commit=False)
        async with sessions() as session:
            async with session.begin():
                return await ensure_demo_workspace(session, name=name)
    finally:
        await engine.dispose()


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint for provisioning the shared DEMO Workspace."""
    _ = argv
    dsn = os.environ.get("DATABASE_URL", "").strip()
    if not dsn:
        logger.error("DATABASE_URL is required")
        return 1
    demo = asyncio.run(bootstrap_demo_workspace(dsn))
    logger.info("DEMO workspace ready: %s (%s)", demo.id, demo.name)
    print(demo.id)
    return 0


if __name__ == "__main__":
    logging.basicConfig(level=os.environ.get("LOG_LEVEL", "INFO").upper())
    sys.exit(main())

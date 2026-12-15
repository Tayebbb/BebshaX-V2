"""Self-contained SQL migration runner for the jobs schema (INF-05)."""

from __future__ import annotations

import logging
import os
import sys
from pathlib import Path

import psycopg

logger = logging.getLogger("bebshax.jobs.migrate")

MIGRATIONS_DIR = Path(__file__).resolve().parent / "migrations"
MIGRATION_FILES = (
    "0001_jobs.sql",
    "0002_jobs_idempotency_and_cancel.sql",
)
ROLLBACK_FILES = (
    "0002_jobs_idempotency_and_cancel_down.sql",
    "0001_jobs_down.sql",
)
LATEST_MIGRATION_VERSION = "0002_jobs_idempotency_and_cancel"


def _read_sql(filename: str) -> str:
    return (MIGRATIONS_DIR / filename).read_text(encoding="utf-8")


def apply_migrations(dsn: str) -> None:
    """Apply all jobs schema migrations in order idempotently."""
    with psycopg.connect(dsn, connect_timeout=5) as conn:
        with conn.cursor() as cur:
            for filename in MIGRATION_FILES:
                cur.execute(_read_sql(filename))
        conn.commit()


def rollback_migrations(dsn: str) -> None:
    """Roll back all jobs schema migrations in reverse order."""
    with psycopg.connect(dsn, connect_timeout=5) as conn:
        with conn.cursor() as cur:
            for filename in ROLLBACK_FILES:
                cur.execute(_read_sql(filename))
        conn.commit()


def check_migrations_applied(conn: psycopg.Connection) -> bool:
    """Return True if the latest jobs migration has been recorded and `jobs` exists."""
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT EXISTS (
                SELECT 1 FROM information_schema.tables
                WHERE table_schema = 'public' AND table_name = 'jobs_schema_migrations'
            ) AND EXISTS (
                SELECT 1 FROM information_schema.tables
                WHERE table_schema = 'public' AND table_name = 'jobs'
            )
            """
        )
        row = cur.fetchone()
        if not row or not row[0]:
            return False
        cur.execute(
            "SELECT 1 FROM jobs_schema_migrations WHERE version = %s",
            (LATEST_MIGRATION_VERSION,),
        )
        return cur.fetchone() is not None


def main(argv: list[str] | None = None) -> int:
    args = argv if argv is not None else sys.argv[1:]
    dsn = os.environ.get("DATABASE_URL", "").strip()
    if not dsn:
        logger.error("DATABASE_URL is required")
        return 1
    if args and args[0] == "down":
        rollback_migrations(dsn)
        logger.info("rolled back jobs migrations")
    else:
        apply_migrations(dsn)
        logger.info("applied jobs migrations")
    return 0


if __name__ == "__main__":
    logging.basicConfig(level=os.environ.get("LOG_LEVEL", "INFO").upper())
    sys.exit(main())

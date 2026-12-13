"""Self-contained SQL migration runner for the jobs schema (INF-05)."""
from __future__ import annotations

import logging
import os
import sys
from pathlib import Path

import psycopg

logger = logging.getLogger("bebshax.jobs.migrate")

MIGRATIONS_DIR = Path(__file__).resolve().parent / "migrations"
LATEST_MIGRATION_VERSION = "0001_jobs"


def _read_sql(filename: str) -> str:
    return (MIGRATIONS_DIR / filename).read_text(encoding="utf-8")


def apply_migrations(dsn: str) -> None:
    """Apply the jobs schema idempotently."""
    sql = _read_sql("0001_jobs.sql")
    with psycopg.connect(dsn, connect_timeout=5) as conn:
        with conn.cursor() as cur:
            cur.execute(sql)
        conn.commit()


def rollback_migrations(dsn: str) -> None:
    """Drop the jobs schema (for up/down migration verification)."""
    sql = _read_sql("0001_jobs_down.sql")
    with psycopg.connect(dsn, connect_timeout=5) as conn:
        with conn.cursor() as cur:
            cur.execute(sql)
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

"""Minimal worker entrypoint for INF-04 (heartbeat loop; full queue lands in INF-05)."""
from __future__ import annotations

import logging
import os
import signal
import socket
import sys
import time

import psycopg

logging.basicConfig(
    level=os.environ.get("LOG_LEVEL", "INFO").upper(),
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)
logger = logging.getLogger("bebshax.jobs.worker")

_HEARTBEAT_DDL = """
CREATE TABLE IF NOT EXISTS worker_heartbeat (
    worker_id TEXT PRIMARY KEY,
    started_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    last_seen_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    status TEXT NOT NULL DEFAULT 'idle'
);
"""


def _upsert_heartbeat(dsn: str, worker_id: str, status: str = "idle") -> None:
    with psycopg.connect(dsn, connect_timeout=5) as conn:
        with conn.cursor() as cur:
            cur.execute(_HEARTBEAT_DDL)
            cur.execute(
                """
                INSERT INTO worker_heartbeat (worker_id, started_at, last_seen_at, status)
                VALUES (%s, NOW(), NOW(), %s)
                ON CONFLICT (worker_id)
                DO UPDATE SET last_seen_at = NOW(), status = EXCLUDED.status
                """,
                (worker_id, status),
            )
        conn.commit()


def main() -> int:
    dsn = os.environ.get("DATABASE_URL", "").strip()
    if not dsn and not os.environ.get("PGHOST", "").strip():
        logger.error("DATABASE_URL (or PGHOST) is required")
        return 1

    interval_s = max(1, int(os.environ.get("WORKER_HEARTBEAT_INTERVAL_S", "20")))
    worker_id = os.environ.get("WORKER_ID") or f"{socket.gethostname()}-{os.getpid()}"
    stop = False

    def _handle_signal(signum: int, _frame: object) -> None:
        nonlocal stop
        logger.info("received signal %s; shutting down worker %s", signum, worker_id)
        stop = True

    signal.signal(signal.SIGTERM, _handle_signal)
    signal.signal(signal.SIGINT, _handle_signal)

    logger.info("starting worker_id=%s heartbeat_interval_s=%d", worker_id, interval_s)
    while not stop:
        try:
            _upsert_heartbeat(dsn, worker_id, status="idle")
        except Exception:  # noqa: BLE001
            logger.exception("worker heartbeat failed; retrying")
        for _ in range(interval_s):
            if stop:
                break
            time.sleep(1)

    logger.info("worker_id=%s stopped", worker_id)
    return 0


if __name__ == "__main__":
    sys.exit(main())

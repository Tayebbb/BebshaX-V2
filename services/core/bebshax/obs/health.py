"""Minimal FastAPI liveness/readiness service with in-process job worker (INF-04 / INF-05).

Exposes `/healthz` and `/readyz` without touching Pantha's `bebshax.api` package.
On startup (when `DATABASE_URL` is set), automatically applies the `jobs` SQL
migrations and launches `JobWorker` as a background asyncio task, with clean
shutdown on exit.
"""

from __future__ import annotations

import asyncio
import logging
import os
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from functools import partial
from typing import Any, AsyncIterator

import psycopg
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from psycopg_pool import AsyncConnectionPool
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from bebshax.api.errors import register_api_error_handling
from bebshax.api.router import v1_router
from bebshax.data.database import create_engine
from bebshax.domain.sources.dispatch import reconcile_pending_source_dispatches
from bebshax.domain.sources.embedding import configured_evidence_embeddings
from bebshax.domain.sources.embedding_jobs import reconcile_source_embeddings
from bebshax.domain.sources.expiry import expire_sources
from bebshax.domain.sources.ingestion_reconcile import reconcile_failed_source_jobs
from bebshax.jobs.handlers import default_handlers
from bebshax.jobs.interview_reply import persona_reply
from bebshax.jobs.migrate import (
    LATEST_MIGRATION_VERSION,
    apply_migrations,
    check_migrations_applied,
)
from bebshax.jobs.queue import JobQueue
from bebshax.jobs.reconcile import make_on_job_terminal, reconcile_runs
from bebshax.jobs.worker import JobWorker

logger = logging.getLogger(__name__)


def _cors_origins() -> list[str]:
    raw = os.environ.get("CORS_ORIGINS", "http://localhost:5173")
    return [o.strip() for o in raw.split(",") if o.strip()]


def _worker_disabled() -> bool:
    return os.environ.get("BEBSHAX_DISABLE_WORKER", "").strip().lower() in {"1", "true", "yes"}


async def _reconcile_jobs(
    sessions: async_sessionmaker[AsyncSession],
    queue: JobQueue,
    *,
    embeddings_enabled: bool = False,
) -> None:
    await reconcile_runs(sessions, queue)
    async with sessions.begin() as session:
        await expire_sources(session)
    async with sessions.begin() as session:
        await reconcile_pending_source_dispatches(session, queue)
    async with sessions.begin() as session:
        await reconcile_failed_source_jobs(session)
    await reconcile_source_embeddings(sessions, enabled=embeddings_enabled)


def create_app() -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        dsn = os.environ.get("DATABASE_URL", "").strip()
        pool: AsyncConnectionPool | None = None
        worker: JobWorker | None = None
        db_engine: AsyncEngine | None = None
        app.state.pool = None
        app.state.queue = None
        app.state.worker = None
        if not hasattr(app.state, "session_factory"):
            app.state.session_factory = None
        app.state.db_engine = None

        try:
            if dsn:
                await asyncio.to_thread(apply_migrations, dsn)
                pool = AsyncConnectionPool(conninfo=dsn, min_size=1, max_size=4, open=False)
                await pool.open(wait=True)
                queue = JobQueue(pool)
                app.state.pool = pool
                app.state.queue = queue
                db_engine = create_engine(dsn)
                app.state.db_engine = db_engine
                app.state.session_factory = async_sessionmaker(db_engine, expire_on_commit=False)

                if not _worker_disabled():
                    embeddings = configured_evidence_embeddings()
                    worker = JobWorker(
                        queue=queue,
                        handlers=default_handlers(
                            session_factory=app.state.session_factory,
                            dsn=dsn,
                            queue=queue,
                            source_embeddings=embeddings,
                        ),
                        on_job_terminal=make_on_job_terminal(app.state.session_factory),
                        reconcile=partial(
                            _reconcile_jobs,
                            app.state.session_factory,
                            queue,
                            embeddings_enabled=embeddings is not None,
                        ),
                    )
                    worker.start()
                    app.state.worker = worker
            else:
                logger.warning("DATABASE_URL is not set; skipping startup migrations and job worker")

            yield
        finally:
            if worker is not None:
                await worker.stop(timeout=10.0)
            if pool is not None:
                await pool.close()
            if db_engine is not None:
                await db_engine.dispose()
            app.state.worker = None
            app.state.queue = None
            app.state.pool = None
            app.state.db_engine = None
            if dsn:
                app.state.session_factory = None

    app = FastAPI(
        title="BebshaX V2 Core Service",
        docs_url=None if os.environ.get("BEBSHAX_ENV") == "production" else "/docs",
        redoc_url=None,
        lifespan=lifespan,
    )
    app.state.persona_responder = persona_reply
    app.add_middleware(
        CORSMiddleware,
        allow_origins=_cors_origins(),
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["ETag"],
    )
    register_api_error_handling(app)
    app.include_router(v1_router)

    @app.get("/healthz")
    def healthz() -> JSONResponse:
        worker: JobWorker | None = getattr(app.state, "worker", None)
        dsn = os.environ.get("DATABASE_URL", "").strip()
        healthy = True
        if _worker_disabled():
            worker_state = "disabled"
        elif worker is not None:
            if worker.is_running:
                worker_state = "running"
            elif worker.has_crashed:
                worker_state = "crashed"
                healthy = False
            else:
                worker_state = "stopped"
                healthy = False
        elif dsn:
            worker_state = "stopped"
            healthy = False
        else:
            worker_state = "not_configured"

        return JSONResponse(
            status_code=200 if healthy else 503,
            content={
                "status": "ok" if healthy else "unhealthy",
                "service": "bebshax-backend",
                "mode": os.environ.get("BEBSHAX_MODE", "FAKE"),
                "worker": worker_state,
                "ts": datetime.now(timezone.utc).isoformat(),
            },
        )

    @app.get("/readyz")
    def readyz() -> JSONResponse:
        dsn = os.environ.get("DATABASE_URL", "").strip()
        checks: dict[str, dict[str, Any]] = {}

        if not dsn:
            checks["database"] = {"ok": False, "error": "DATABASE_URL is not set"}
            checks["migrations"] = {"ok": False, "error": "DATABASE_URL is not set"}
            return JSONResponse(status_code=503, content={"status": "not_ready", "checks": checks})

        try:
            with psycopg.connect(dsn, connect_timeout=3) as conn:
                with conn.cursor() as cur:
                    cur.execute("SELECT 1")
                checks["database"] = {"ok": True}
                migrated = check_migrations_applied(conn)
                if migrated:
                    checks["migrations"] = {"ok": True, "version": LATEST_MIGRATION_VERSION}
                else:
                    checks["migrations"] = {
                        "ok": False,
                        "error": f"migration {LATEST_MIGRATION_VERSION} not applied",
                    }
                    return JSONResponse(
                        status_code=503,
                        content={"status": "not_ready", "checks": checks},
                    )
            return JSONResponse(status_code=200, content={"status": "ready", "checks": checks})
        except Exception as exc:  # noqa: BLE001
            checks["database"] = {"ok": False, "error": type(exc).__name__}
            checks["migrations"] = {"ok": False, "error": "database unreachable"}
            return JSONResponse(status_code=503, content={"status": "not_ready", "checks": checks})

    return app


app = create_app()

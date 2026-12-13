"""Minimal FastAPI liveness/readiness service (INF-04).

Exposes `/healthz` and `/readyz` without touching Pantha's `bebshax.api` package.
When BE-01..BE-07 land, the API container entrypoint switches to `bebshax.api`.
"""
from __future__ import annotations

import os
from datetime import datetime, timezone
from typing import Any

import psycopg
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse


def _cors_origins() -> list[str]:
    raw = os.environ.get("CORS_ORIGINS", "http://localhost:5173")
    return [o.strip() for o in raw.split(",") if o.strip()]


def create_app() -> FastAPI:
    app = FastAPI(
        title="BebshaX V2 Core Health Service",
        docs_url=None if os.environ.get("BEBSHAX_ENV") == "production" else "/docs",
        redoc_url=None,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=_cors_origins(),
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.get("/healthz")
    def healthz() -> dict[str, Any]:
        return {
            "status": "ok",
            "service": "bebshax-api",
            "env": os.environ.get("BEBSHAX_ENV", "local"),
            "mode": os.environ.get("BEBSHAX_LLM_MODE", "FAKE"),
            "ts": datetime.now(timezone.utc).isoformat(),
        }

    @app.get("/readyz")
    def readyz() -> JSONResponse:
        dsn = os.environ.get("DATABASE_URL", "").strip()
        has_pg_env = bool(os.environ.get("PGHOST", "").strip())
        ttl_s = int(os.environ.get("WORKER_HEARTBEAT_TTL_S", "60"))
        require_worker = os.environ.get("REQUIRE_WORKER_HEARTBEAT", "true").lower() in {"1", "true", "yes"}

        checks: dict[str, dict[str, Any]] = {}
        ok = True

        if not dsn and not has_pg_env:
            checks["database"] = {"ok": False, "error": "DATABASE_URL is not set"}
            return JSONResponse(status_code=503, content={"status": "not_ready", "checks": checks})

        try:
            with psycopg.connect(dsn, connect_timeout=3) as conn:
                with conn.cursor() as cur:
                    cur.execute("SELECT 1")
                    checks["database"] = {"ok": True}

                    cur.execute("SELECT extversion FROM pg_extension WHERE extname = 'vector'")
                    row = cur.fetchone()
                    if row:
                        checks["pgvector"] = {"ok": True, "version": row[0]}
                    else:
                        checks["pgvector"] = {"ok": False, "error": "vector extension not installed"}
                        ok = False

                    cur.execute(
                        """
                        SELECT EXISTS (
                            SELECT 1 FROM information_schema.tables
                            WHERE table_schema = 'public' AND table_name = 'worker_heartbeat'
                        )
                        """
                    )
                    has_hb_table = bool(cur.fetchone()[0])
                    if not has_hb_table:
                        checks["worker"] = {
                            "ok": not require_worker,
                            "detail": "worker_heartbeat table not initialized yet",
                        }
                        if require_worker:
                            ok = False
                    else:
                        cur.execute(
                            """
                            SELECT worker_id, EXTRACT(EPOCH FROM (NOW() - last_seen_at)) AS age_s
                            FROM worker_heartbeat
                            WHERE last_seen_at >= NOW() - (%s * INTERVAL '1 second')
                            ORDER BY last_seen_at DESC
                            LIMIT 1
                            """,
                            (ttl_s,),
                        )
                        hb = cur.fetchone()
                        if hb:
                            checks["worker"] = {
                                "ok": True,
                                "worker_id": hb[0],
                                "age_s": round(float(hb[1]), 2),
                            }
                        else:
                            checks["worker"] = {
                                "ok": not require_worker,
                                "error": f"no worker heartbeat within {ttl_s}s",
                            }
                            if require_worker:
                                ok = False
        except Exception as exc:  # noqa: BLE001
            checks["database"] = {"ok": False, "error": type(exc).__name__}
            ok = False

        status_code = 200 if ok else 503
        return JSONResponse(
            status_code=status_code,
            content={"status": "ready" if ok else "not_ready", "checks": checks},
        )

    return app


app = create_app()

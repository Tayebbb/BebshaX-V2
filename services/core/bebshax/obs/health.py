"""Minimal FastAPI liveness/readiness service (INF-04).

Exposes `/healthz` and `/readyz` without touching Pantha's `bebshax.api` package.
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
        title="BebshaX V2 Core Service",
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
            "service": "bebshax-backend",
            "mode": os.environ.get("BEBSHAX_MODE", "FAKE"),
            "ts": datetime.now(timezone.utc).isoformat(),
        }

    @app.get("/readyz")
    def readyz() -> JSONResponse:
        dsn = os.environ.get("DATABASE_URL", "").strip()
        checks: dict[str, dict[str, Any]] = {}

        if not dsn:
            checks["database"] = {"ok": False, "error": "DATABASE_URL is not set"}
            return JSONResponse(status_code=503, content={"status": "not_ready", "checks": checks})

        try:
            with psycopg.connect(dsn, connect_timeout=3) as conn:
                with conn.cursor() as cur:
                    cur.execute("SELECT 1")
            checks["database"] = {"ok": True}
            return JSONResponse(status_code=200, content={"status": "ready", "checks": checks})
        except Exception as exc:  # noqa: BLE001
            checks["database"] = {"ok": False, "error": type(exc).__name__}
            return JSONResponse(status_code=503, content={"status": "not_ready", "checks": checks})

    return app


app = create_app()

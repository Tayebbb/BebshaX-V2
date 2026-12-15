"""Top-level /v1 API router."""
from __future__ import annotations

from fastapi import APIRouter

from .insights import router as insights_router
from .me import router as me_router
from .runs import router as runs_router
from .sources import router as sources_router
from .studies import router as studies_router

v1_router = APIRouter(prefix="/v1")
v1_router.include_router(me_router)
v1_router.include_router(studies_router)
v1_router.include_router(sources_router)
v1_router.include_router(runs_router)
v1_router.include_router(insights_router)

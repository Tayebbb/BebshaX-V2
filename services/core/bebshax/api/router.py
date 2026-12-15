"""Top-level /v1 API router."""
from __future__ import annotations

from fastapi import APIRouter

from .about import router as about_router
from .insights import router as insights_router
from .interviews import router as interviews_router
from .me import router as me_router
from .results import router as results_router
from .runs import router as runs_router
from .sources import router as sources_router
from .studies import router as studies_router

v1_router = APIRouter(prefix="/v1")
v1_router.include_router(me_router)
v1_router.include_router(studies_router)
v1_router.include_router(sources_router)
v1_router.include_router(runs_router)
v1_router.include_router(insights_router)
v1_router.include_router(results_router)
v1_router.include_router(interviews_router)
v1_router.include_router(about_router)

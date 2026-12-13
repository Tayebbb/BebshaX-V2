"""Top-level /v1 API router."""
from __future__ import annotations

from fastapi import APIRouter

from .me import router as me_router

v1_router = APIRouter(prefix="/v1")
v1_router.include_router(me_router)

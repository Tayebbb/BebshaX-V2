"""HTTP route for GET /v1/me."""
from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from bebshax.api.auth import VerifiedIdentity, require_identity
from bebshax.api.db import get_db_session

from .schemas import MeResponse
from .service import provision_or_refresh_me

router = APIRouter(tags=["Identity"])


@router.get("/me", response_model=MeResponse)
async def get_me(
    identity: Annotated[VerifiedIdentity, Depends(require_identity)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> MeResponse:
    """Return the authenticated User and accessible Workspaces, provisioning on first sign-in."""
    return await provision_or_refresh_me(session, identity)

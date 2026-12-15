"""HTTP routes for simulated persona interviews."""
from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.ext.asyncio import AsyncSession

from bebshax.api.db import get_db_session
from bebshax.api.validation import parse_json_model, strip_html_and_trim
from bebshax.api.workspaces import WorkspaceAccess, require_resource_access
from bebshax.data.models.interviews import Interview
from bebshax.data.models.runs import Run
from bebshax.errors import ApiError

from .service import ask, create_interview

router = APIRouter(tags=["Interviews"])
_run_write = require_resource_access(Run, writable=True)
_interview_write = require_resource_access(Interview, writable=True, id_param="iid")
Session = Annotated[AsyncSession, Depends(get_db_session)]


class InterviewCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    probe: str = Field(min_length=1, max_length=300)


class InterviewTurnCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    text: str = Field(min_length=1, max_length=600)


@router.post("/runs/{id}/personas/{pid}/interviews", status_code=201)
async def create_interview_route(
    id: str, pid: str, request: Request,
    access: Annotated[WorkspaceAccess, Depends(_run_write)], session: Session,
) -> dict:
    """Open a simulated interview with one Panel Member of a published Run."""
    payload = await parse_json_model(request, InterviewCreate, max_bytes=4096)
    return await create_interview(session, access, id, pid, strip_html_and_trim(payload.probe) or payload.probe)


@router.post("/interviews/{iid}/turns", status_code=200)
async def create_turn_route(
    iid: str, request: Request,
    access: Annotated[WorkspaceAccess, Depends(_interview_write)], session: Session,
) -> dict:
    """Ask the persona one question and return its SYNTHETIC reply."""
    payload = await parse_json_model(request, InterviewTurnCreate, max_bytes=4096)
    responder = getattr(request.app.state, "persona_responder", None)
    if responder is None:
        raise ApiError(503, "UNAVAILABLE", "Interviews are not available on this server.")
    return await ask(session, access, iid, strip_html_and_trim(payload.text) or payload.text, responder)

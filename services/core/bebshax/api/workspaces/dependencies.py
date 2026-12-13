"""FastAPI dependencies for Workspace and resource authorization."""
from __future__ import annotations

from collections.abc import Callable, Coroutine
from typing import Annotated, Any

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from bebshax.api.auth import VerifiedIdentity, require_identity
from bebshax.api.db import get_db_session

from .access import WorkspaceAccess, resolve_resource_workspace, resolve_workspace_access


async def require_workspace_read(
    ws: str,
    identity: Annotated[VerifiedIdentity, Depends(require_identity)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> WorkspaceAccess:
    """Authorize read access to the path's `{ws}` Workspace."""
    return await resolve_workspace_access(session, identity, ws, writable=False)


async def require_workspace_write(
    ws: str,
    identity: Annotated[VerifiedIdentity, Depends(require_identity)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> WorkspaceAccess:
    """Authorize write access to the path's `{ws}` Workspace."""
    return await resolve_workspace_access(session, identity, ws, writable=True)


def require_resource_access(
    model: type[Any],
    *,
    writable: bool = False,
    id_param: str = "id",
    parent_param: str | None = None,
    parent_column: Any | None = None,
) -> Callable[..., Coroutine[Any, Any, WorkspaceAccess]]:
    """Build a FastAPI dependency that authorizes access to a direct or nested resource."""
    if (parent_param is None) != (parent_column is None):
        raise ValueError("parent_param and parent_column must be provided together.")

    async def _dependency(
        request: Request,
        identity: Annotated[VerifiedIdentity, Depends(require_identity)],
        session: Annotated[AsyncSession, Depends(get_db_session)],
    ) -> WorkspaceAccess:
        resource_id = request.path_params[id_param]
        filters = ()
        if parent_param is not None and parent_column is not None:
            filters = (parent_column == request.path_params[parent_param],)
        return await resolve_resource_workspace(
            session,
            identity,
            model,
            resource_id,
            writable=writable,
            filters=filters,
        )

    return _dependency

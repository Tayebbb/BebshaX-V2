"""Workspace and resource authorization queries reusable across /v1 routes."""
from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any, Literal

from sqlalchemy import and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql import ColumnElement

from bebshax.api.auth.verifier import VerifiedIdentity
from bebshax.api.errors import ApiError
from bebshax.data.models.studies import User, Workspace
from bebshax.data.repository import WorkspaceRepository


@dataclass(frozen=True, slots=True)
class WorkspaceAccess:
    """Authorized Workspace context resolved from the database for a single request."""

    workspace_id: str
    kind: Literal["PERSONAL", "DEMO"]
    read_only: bool
    user_id: str | None

    def repository(self, session: AsyncSession) -> WorkspaceRepository:
        """Return a WorkspaceRepository bound to this authorized Workspace."""
        return WorkspaceRepository(session, self.workspace_id)


def _not_found() -> ApiError:
    return ApiError(404, "NOT_FOUND", "Resource not found.")


def _read_only_workspace() -> ApiError:
    return ApiError(403, "READ_ONLY_WORKSPACE", "Demo workspace is read-only.")


def _owner_join_condition(identity: VerifiedIdentity) -> ColumnElement[bool]:
    return and_(
        User.id == Workspace.owner_user_id,
        User.firebase_uid == identity.uid,
    )


def _accessible_workspace_condition() -> ColumnElement[bool]:
    return or_(
        Workspace.kind == "DEMO",
        and_(
            Workspace.kind == "PERSONAL",
            User.id.is_not(None),
        ),
    )


def _to_access(row: Any, *, writable: bool) -> WorkspaceAccess:
    kind: Literal["PERSONAL", "DEMO"] = row["kind"]
    access = WorkspaceAccess(
        workspace_id=row["workspace_id"],
        kind=kind,
        read_only=(kind == "DEMO"),
        user_id=row["user_id"],
    )
    if writable and access.read_only:
        raise _read_only_workspace()
    return access


async def resolve_workspace_access(
    session: AsyncSession,
    identity: VerifiedIdentity,
    workspace_id: str,
    *,
    writable: bool = False,
) -> WorkspaceAccess:
    """Resolve and authorize access to a Workspace ID in a single database query.

    Allows verified Firebase identities with no local User row to read the shared
    DEMO Workspace without provisioning. Missing and foreign Workspaces both raise
    the identical 404 NOT_FOUND error. Mutations on DEMO raise 403 READ_ONLY_WORKSPACE.
    """
    stmt = (
        select(
            Workspace.id.label("workspace_id"),
            Workspace.kind.label("kind"),
            User.id.label("user_id"),
        )
        .select_from(Workspace)
        .outerjoin(User, _owner_join_condition(identity))
        .where(
            Workspace.id == workspace_id,
            _accessible_workspace_condition(),
        )
    )
    row = (await session.execute(stmt)).mappings().one_or_none()
    if row is None:
        raise _not_found()
    return _to_access(row, writable=writable)


async def resolve_resource_workspace(
    session: AsyncSession,
    identity: VerifiedIdentity,
    model: type[Any],
    resource_id: str,
    *,
    writable: bool = False,
    filters: Sequence[ColumnElement[bool]] = (),
) -> WorkspaceAccess:
    """Resolve a direct or nested resource ID with Workspace authorization in one query.

    Missing resources, foreign-Workspace resources, and mismatched parent-child IDs
    all raise the identical 404 NOT_FOUND error. Mutations on accessible DEMO
    resources raise 403 READ_ONLY_WORKSPACE.
    """
    stmt = (
        select(
            Workspace.id.label("workspace_id"),
            Workspace.kind.label("kind"),
            User.id.label("user_id"),
        )
        .select_from(model)
        .join(Workspace, Workspace.id == model.workspace_id)
        .outerjoin(User, _owner_join_condition(identity))
        .where(
            model.id == resource_id,
            *filters,
            _accessible_workspace_condition(),
        )
    )
    row = (await session.execute(stmt)).mappings().one_or_none()
    if row is None:
        raise _not_found()
    return _to_access(row, writable=writable)

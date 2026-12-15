"""Transactional User and personal Workspace provisioning for /v1/me."""
from __future__ import annotations

from sqlalchemy import and_, case, or_, select, text
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from bebshax.api.auth.verifier import VerifiedIdentity
from bebshax.data.models.studies import User, Workspace

from .samples import sample_studies_enabled, seed_sample_studies
from .schemas import MeResponse, UserOut, WorkspaceOut

_MAX_NAME_LEN = 120
_WORKSPACE_SUFFIX = "'s Workspace"


def resolve_display_name(raw_name: str | None, email: str) -> str:
    """Return a bounded display name, falling back to the email local part."""
    if raw_name is not None and raw_name.strip():
        return raw_name.strip()[:_MAX_NAME_LEN]
    local_part = email.split("@", 1)[0].strip()
    return (local_part or "User")[:_MAX_NAME_LEN]


def personal_workspace_name(display_name: str) -> str:
    """Build a bounded personal Workspace name from the user's display name."""
    max_prefix = _MAX_NAME_LEN - len(_WORKSPACE_SUFFIX)
    return f"{display_name[:max_prefix]}{_WORKSPACE_SUFFIX}"


async def provision_or_refresh_me(
    session: AsyncSession,
    identity: VerifiedIdentity,
) -> MeResponse:
    """Create or recover the User and personal Workspace in one transaction."""
    display_name = resolve_display_name(identity.display_name, identity.email)
    workspace_name = personal_workspace_name(display_name)

    async with session.begin():
        user_stmt = (
            pg_insert(User)
            .values(
                firebase_uid=identity.uid,
                email=identity.email,
                display_name=display_name,
            )
            .on_conflict_do_update(
                index_elements=[User.firebase_uid],
                set_={
                    "email": identity.email,
                    "display_name": display_name,
                },
            )
            .returning(User.id, User.email, User.display_name)
        )
        user_row = (await session.execute(user_stmt)).mappings().one()

        ws_stmt = (
            pg_insert(Workspace)
            .values(
                owner_user_id=user_row["id"],
                kind="PERSONAL",
                name=workspace_name,
            )
            .on_conflict_do_nothing(
                index_elements=[Workspace.owner_user_id],
                index_where=text("kind = 'PERSONAL'"),
            )
            .returning(Workspace.id)
        )
        created = (await session.execute(ws_stmt)).scalar_one_or_none()
        if created is not None and sample_studies_enabled():
            await seed_sample_studies(session, created)

        ws_query = (
            select(Workspace.id, Workspace.name, Workspace.kind)
            .where(
                or_(
                    and_(Workspace.owner_user_id == user_row["id"], Workspace.kind == "PERSONAL"),
                    Workspace.kind == "DEMO",
                )
            )
            .order_by(
                case((Workspace.kind == "PERSONAL", 0), else_=1),
                Workspace.created_at.asc(),
                Workspace.id.asc(),
            )
        )
        ws_rows = (await session.execute(ws_query)).mappings().all()

    return MeResponse(
        user=UserOut(
            id=user_row["id"],
            email=user_row["email"],
            display_name=user_row["display_name"],
        ),
        workspaces=[
            WorkspaceOut(
                id=row["id"],
                name=row["name"],
                kind=row["kind"],
                read_only=(row["kind"] == "DEMO"),
            )
            for row in ws_rows
        ],
    )

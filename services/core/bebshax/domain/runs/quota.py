"""Per-user rolling-hour Run execution quota admission."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
import math

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from bebshax.data.models.runs import Run
from bebshax.data.models.studies import User, Workspace

USER_RUN_LIMIT = 5
USER_RUN_WINDOW = timedelta(hours=1)


class UserRunRateLimitExceeded(Exception):
    """Raised when a user exceeds the rolling-hour newly accepted Run quota."""

    def __init__(self, *, retry_after_s: int, limit: int = USER_RUN_LIMIT) -> None:
        self.retry_after_s = retry_after_s
        self.limit = limit
        super().__init__(f"Rate limit exceeded. Retry after {retry_after_s} seconds.")


async def enforce_user_run_quota(
    session: AsyncSession,
    *,
    user_id: str,
    now: datetime | None = None,
) -> None:
    """Lock the User row and enforce the rolling-hour quota across all owned Workspaces."""
    await session.execute(select(User.id).where(User.id == user_id).with_for_update())

    current = now or datetime.now(timezone.utc)
    window_start = current - USER_RUN_WINDOW

    stmt = (
        select(Run.created_at)
        .join(Workspace, Workspace.id == Run.workspace_id)
        .where(
            Workspace.owner_user_id == user_id,
            Run.mode != "REPLAY",
            Run.created_at > window_start,
        )
        .order_by(Run.created_at.asc())
    )
    created_times = [
        row["created_at"]
        for row in (await session.execute(stmt)).mappings().all()
    ]
    if len(created_times) >= USER_RUN_LIMIT:
        oldest = created_times[0]
        remaining_s = ((oldest + USER_RUN_WINDOW) - current).total_seconds()
        retry_after_s = max(1, math.ceil(remaining_s))
        raise UserRunRateLimitExceeded(retry_after_s=retry_after_s)

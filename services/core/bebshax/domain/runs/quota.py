"""Per-user rolling-hour Run execution quota admission."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
import math

from sqlalchemy import delete, insert, select
from sqlalchemy.ext.asyncio import AsyncSession

from bebshax.data.models.runs import RunAdmission
from bebshax.data.models.studies import User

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
        select(RunAdmission.created_at)
        .where(RunAdmission.user_id == user_id, RunAdmission.created_at > window_start)
        .order_by(RunAdmission.created_at.asc())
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

    await session.execute(delete(RunAdmission).where(
        RunAdmission.user_id == user_id, RunAdmission.created_at <= window_start,
    ))


async def record_run_admission(
    session: AsyncSession, *, user_id: str, run_id: str, created_at: datetime,
) -> None:
    """Charge a successful acceptance in its transaction, independent of the Study lifecycle."""
    await session.execute(insert(RunAdmission).values(
        user_id=user_id, run_id=run_id, created_at=created_at,
    ))

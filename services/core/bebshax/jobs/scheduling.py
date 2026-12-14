"""Schedule or reopen keyed background jobs inside an application transaction."""

from __future__ import annotations

from datetime import timedelta

from sqlalchemy import ColumnElement, Select, and_, column, func, literal, select, table
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

_jobs = table(
    "jobs",
    column("id"),
    column("kind"),
    column("idempotency_key"),
    column("payload"),
    column("status"),
    column("attempts"),
    column("run_after"),
    column("updated_at"),
    column("locked_at"),
    column("last_error"),
    column("result"),
    column("cancel_requested"),
)


def _cooled_down(cooldown: timedelta) -> ColumnElement[bool]:
    return and_(
        _jobs.c.status.in_(("failed", "succeeded")),
        _jobs.c.updated_at < func.statement_timestamp() - cooldown,
    )


def retryable_job_key(key: ColumnElement[str], *, cooldown: timedelta) -> ColumnElement[bool]:
    """Filter candidates before they count toward the caller's batch limit."""
    return ~select(_jobs.c.id).where(_jobs.c.idempotency_key == key, ~_cooled_down(cooldown)).exists()


async def schedule_retryable_jobs(
    session: AsyncSession,
    kind: str,
    candidates: Select,
    *,
    cooldown: timedelta,
) -> int:
    """Insert selected (key, payload) rows or reopen cooled-down jobs of the same kind."""
    statement = insert(_jobs).from_select(
        ("id", "kind", "idempotency_key", "payload"),
        candidates.with_only_columns(
            func.gen_random_uuid(),
            literal(kind),
            *candidates.selected_columns,
        ),
    )
    upsert = statement.on_conflict_do_update(
        index_elements=(_jobs.c.idempotency_key,),
        index_where=_jobs.c.idempotency_key.is_not(None),
        set_={
            "status": "queued",
            "attempts": 0,
            "run_after": func.now(),
            "updated_at": func.now(),
            "locked_at": None,
            "last_error": None,
            "result": None,
            "cancel_requested": False,
        },
        where=and_(_jobs.c.kind == statement.excluded.kind, _cooled_down(cooldown)),
    ).returning(_jobs.c.id)
    result = await session.execute(upsert)
    return len(result.all())

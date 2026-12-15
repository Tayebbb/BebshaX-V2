"""Worker handler for executing the planning phase of an accepted Run (`run.plan`)."""

from __future__ import annotations

from typing import Any

from langgraph.checkpoint.memory import InMemorySaver
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from bebshax.agents.fake_llm import FakeLLM
from bebshax.agents.runner import ResearchRunner
from bebshax.data.models.runs import Run
from bebshax.domain.runs.cancellation import cancel_run_in_worker
from bebshax.jobs.queue import Job
from bebshax.jobs.run_common import (
    CancelCheck,
    LeaseCheck,
    build_initial_state,
    build_queue_lease_check,
    build_usage_dict,
    build_worker_runtime,
    postgres_checkpointer,
)
from bebshax.llm import Mode


async def run_plan_job(
    job: Job,
    is_cancelled: CancelCheck | None = None,
    *,
    session_factory: async_sessionmaker[AsyncSession] | None = None,
    checkpointer: Any = None,
    dsn: str | None = None,
    fake_llm: FakeLLM | None = None,
    queue: Any = None,
    lease_check: LeaseCheck | None = None,
) -> dict[str, Any]:
    """Execute the planning phase for an accepted Run and pause at approval."""
    from bebshax.jobs.worker import JobCancelledError

    if session_factory is None:
        raise RuntimeError("session_factory is required for run.plan jobs")

    payload = job.payload or {}
    run_id = str(job.run_id or payload["run_id"])
    workspace_id = str(payload["workspace_id"])

    if is_cancelled is not None and await is_cancelled():
        async with session_factory() as session:
            check = build_queue_lease_check(job, queue=queue, lease_check=lease_check, session=session)
            await cancel_run_in_worker(session, workspace_id=workspace_id, run_id=run_id, lease_check=check)
        raise JobCancelledError(f"Job {job.id} cancelled")

    async with session_factory() as session:
        effective_lease_check = build_queue_lease_check(
            job,
            queue=queue,
            lease_check=lease_check,
            session=session,
        )
        async with session.begin():
            res = await session.execute(select(Run.__table__).where(Run.workspace_id == workspace_id, Run.id == run_id))
            run_row = res.mappings().one_or_none()
        if run_row is None:
            return {"run_id": run_id, "status": "NOT_FOUND"}
        run = dict(run_row)
        if run["status"] != "PLANNING":
            return {"run_id": run_id, "status": run["status"]}
        if run.get("cancel_requested"):
            final = await cancel_run_in_worker(
                session,
                workspace_id=workspace_id,
                run_id=run_id,
                lease_check=effective_lease_check,
            )
            return {"run_id": run_id, "status": final}

        mode_name = str(run["mode"]).upper()
        if mode_name not in (Mode.FAKE.value, Mode.LIVE.value):
            raise ValueError(f"Only FAKE and LIVE modes are supported by the job worker (got {mode_name!r})")

        ctx, store, deps = build_worker_runtime(
            session,
            run,
            workspace_id=workspace_id,
            run_id=run_id,
            mode_name=mode_name,
            fake_llm=fake_llm,
            durable=bool(dsn),
            lease_check=effective_lease_check,
            sessions=session_factory,
        )
        initial_state = build_initial_state(run, mode_name=mode_name)

        if checkpointer is not None:
            outcome = await ResearchRunner(deps, checkpointer).start(initial_state)
        elif dsn:
            async with postgres_checkpointer(dsn) as saver:
                outcome = await ResearchRunner(deps, saver).start(initial_state)
        else:
            outcome = await ResearchRunner(deps, InMemorySaver()).start(initial_state)

        plan_step = await store.get_step(run_id, "planner:v1")
        plan_data = plan_step["update"]["plan"] if plan_step and isinstance(plan_step.get("update"), dict) else None
        plan_ver = (
            plan_step["update"].get("plan_version", 1)
            if plan_step and isinstance(plan_step.get("update"), dict)
            else None
        )
        failure_data = next(
            (p.get("failure") for t, _, p, _ in store.pending_events if t == "run.failed"),
            None,
        )
        final_usage = build_usage_dict(ctx)

        if not dsn and isinstance(session, AsyncSession) and session.in_transaction():
            await session.rollback()
        async with session.begin():
            final_status = await store.flush(
                session,
                final_status=outcome.status,
                plan=plan_data,
                plan_version=plan_ver,
                usage=final_usage,
                degraded=ctx.degraded,
                failure=failure_data,
                lease_check=effective_lease_check,
            )

    return {"run_id": run_id, "status": final_status}

"""Worker handler for resuming and completing an approved Run (`run.execute`)."""

from __future__ import annotations

from typing import Any

from langgraph.checkpoint.memory import InMemorySaver
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from bebshax.agents.fake_llm import FakeLLM
from bebshax.agents.ports import InsufficientData
from bebshax.agents.runner import ResearchRunner
from bebshax.data.models.runs import PersonaPack, Run
from bebshax.jobs.live_tools import LIVE_DISCLAIMER, pack_attribution
from bebshax.domain.runs.fake_publish import PostgresFakePublishGate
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


async def run_execute_job(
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
    """Resume an approved Run from its LangGraph checkpoint and drive to terminal state."""
    from bebshax.jobs.worker import JobCancelledError

    if session_factory is None:
        raise RuntimeError("session_factory is required for run.execute jobs")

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
        if run["status"] not in ("QUEUED", "RUNNING", "VERIFYING"):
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

        gate = PostgresFakePublishGate(
            workspace_id=workspace_id,
            study_id=run["study_id"],
            run_id=run_id,
            insufficient_data_exc=InsufficientData,
            **(await _live_disclosure(session, run) if mode_name == Mode.LIVE.value else {}),
        )
        ctx, store, deps = build_worker_runtime(
            session,
            run,
            workspace_id=workspace_id,
            run_id=run_id,
            mode_name=mode_name,
            fake_llm=fake_llm,
            durable=bool(dsn),
            lease_check=effective_lease_check,
            gate=gate,
            sessions=session_factory,
        )

        plan_edited = bool(payload.get("plan_edited", False))
        approve_plan = run["plan"] if plan_edited else None
        approve_version = int(run["plan_version"])

        async def _drive(saver: Any) -> Any:
            runner = ResearchRunner(deps, saver)
            state = await runner.app.aget_state(runner.config)
            if state.next:
                has_interrupt = any(getattr(t, "interrupts", ()) for t in (state.tasks or ()))
                if has_interrupt:
                    return await runner.approve(plan=approve_plan, plan_version=approve_version)
                return await runner.resume()
            # Previous attempt finished the graph in the checkpointer but lost lease before DB flush.
            # Re-drive from initial_state while PostgresRunStore reuses any persisted steps.
            fresh_runner = ResearchRunner(deps, InMemorySaver())
            start_outcome = await fresh_runner.start(build_initial_state(run, mode_name=mode_name))
            if start_outcome.interrupted:
                return await fresh_runner.approve(plan=approve_plan, plan_version=approve_version)
            return start_outcome

        if checkpointer is not None:
            outcome = await _drive(checkpointer)
        elif dsn:
            async with postgres_checkpointer(dsn) as saver:
                outcome = await _drive(saver)
        else:
            outcome = await _drive(InMemorySaver())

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
                usage=final_usage,
                degraded=ctx.degraded,
                failure=failure_data,
                lease_check=effective_lease_check,
            )
            if final_status == "PUBLISHED":
                await gate.flush(session)

    return {"run_id": run_id, "status": final_status}


async def _live_disclosure(session: AsyncSession, run: dict[str, Any]) -> dict[str, str]:
    """LIVE briefs carry the simulation disclaimer and the persona dataset's CC-BY attribution."""
    async with session.begin():
        manifest = await session.scalar(select(PersonaPack.manifest).where(PersonaPack.id == run["pack_id"]))
    return {"disclaimer": LIVE_DISCLAIMER, "attribution": pack_attribution(manifest)}

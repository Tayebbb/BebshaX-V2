"""Worker handler for resuming and completing an approved Run (`run.execute`)."""
from __future__ import annotations

from typing import Any, Awaitable, Callable

from langgraph.checkpoint.memory import InMemorySaver
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from bebshax.agents.fake_llm import FakeLLM
from bebshax.agents.ports import InsufficientData, MemoryStore
from bebshax.agents.runner import ResearchRunner
from bebshax.agents.runtime import Deps
from bebshax.data.models.runs import Run
from bebshax.domain.runs.fake_publish import PostgresFakePublishGate
from bebshax.domain.runs.store import PostgresRunStore, cancel_run_in_worker
from bebshax.jobs.queue import Job
from bebshax.llm import Budget, Gateway, GatewayConfig, Mode, Route, RunContext, Tier
from bebshax.tools.fakes import FakeTools

LeaseCheck = Callable[[], Awaitable[bool]]
CancelCheck = Callable[[], Awaitable[bool]]


def _build_fake_gateway(fake_llm: FakeLLM | None = None) -> Gateway:
    cfg = GatewayConfig()
    for tier in Tier:
        cfg.routes[(Mode.FAKE, tier)] = [Route("fake", f"fake-{tier.value}")]
    return Gateway(config=cfg, providers={"fake": (fake_llm or FakeLLM()).provider()})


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
            await cancel_run_in_worker(session, workspace_id=workspace_id, run_id=run_id)
        raise JobCancelledError(f"Job {job.id} cancelled")

    async with session_factory() as session:
        res = await session.execute(
            select(Run.__table__).where(Run.workspace_id == workspace_id, Run.id == run_id)
        )
        run_row = res.mappings().one_or_none()
        if run_row is None:
            return {"run_id": run_id, "status": "NOT_FOUND"}
        run = dict(run_row)
        if run["status"] not in ("QUEUED", "RUNNING", "VERIFYING"):
            return {"run_id": run_id, "status": run["status"]}
        if run.get("cancel_requested"):
            final = await cancel_run_in_worker(session, workspace_id=workspace_id, run_id=run_id)
            return {"run_id": run_id, "status": final}

        mode_name = str(run["mode"]).upper()
        if mode_name != Mode.FAKE.value:
            raise ValueError(f"Only FAKE mode is supported by the job worker right now (got {mode_name!r})")

        budget_cfg = run["budget"]
        usage_cfg = run["usage"]
        budget = Budget(
            max_calls=int(budget_cfg["max_calls"]),
            max_tokens=int(budget_cfg["max_tokens"]),
            used_calls=int(usage_cfg.get("calls", 0)),
            used_tokens=int(usage_cfg.get("tokens_in", 0)) + int(usage_cfg.get("tokens_out", 0)),
        )
        ctx = RunContext(run_id=run_id, mode=Mode.FAKE, budget=budget)
        store = PostgresRunStore(
            session,
            workspace_id=workspace_id,
            run_id=run_id,
            mode=mode_name,
            initial_status=run["status"],
        )

        async def _forward_gateway_event(type_: str, event_payload: dict[str, Any]) -> None:
            await store.emit(run_id, type_, None, event_payload, f"{type_}:{sorted(event_payload.items())}")

        ctx.on_event = _forward_gateway_event
        mem_data = MemoryStore()
        gate = PostgresFakePublishGate(
            workspace_id=workspace_id,
            study_id=run["study_id"],
            run_id=run_id,
            insufficient_data_exc=InsufficientData,
        )
        deps = Deps(
            run_id=run_id,
            workspace_id=workspace_id,
            gateway=_build_fake_gateway(fake_llm),
            llm_ctx=ctx,
            tools=FakeTools(mem_data).registry(),
            store=store,  # type: ignore[arg-type]
            data=mem_data,
            gate=gate,
        )

        plan_edited = bool(payload.get("plan_edited", False))
        approve_plan = run["plan"] if plan_edited else None
        approve_version = int(run["plan_version"])

        async def _drive(saver: Any) -> Any:
            runner = ResearchRunner(deps, saver)
            state = await runner.app.aget_state(runner.config)
            if state.next:
                has_interrupt = any(getattr(t, "interrupts", ()) for t in (state.tasks or ()))
                if run["status"] == "QUEUED" and has_interrupt:
                    return await runner.approve(plan=approve_plan, plan_version=approve_version)
                return await runner.resume()
            # Previous attempt finished the graph in the checkpointer but lost lease before DB flush.
            # Re-drive from initial_state while PostgresRunStore reuses any persisted steps.
            fresh_runner = ResearchRunner(deps, InMemorySaver())
            snap = run["study_snapshot"]
            start_outcome = await fresh_runner.start(
                {
                    "mode": mode_name,
                    "seed": int(run["seed"]),
                    "lang": snap["lang"],
                    "persona_pack": snap["persona_pack"],
                    "study": {
                        "title": snap["title"],
                        "decision_question": snap["decision_question"],
                        "context": snap.get("context") or "",
                        "market": snap["market"],
                        "scenarios": snap["scenarios"],
                    },
                }
            )
            if start_outcome.interrupted:
                return await fresh_runner.approve(plan=approve_plan, plan_version=approve_version)
            return start_outcome

        if checkpointer is not None:
            outcome = await _drive(checkpointer)
        elif dsn:
            from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver

            async with AsyncPostgresSaver.from_conn_string(dsn) as saver:
                await saver.setup()
                outcome = await _drive(saver)
        else:
            outcome = await _drive(InMemorySaver())

        failure_data = next(
            (p.get("failure") for t, _, p, _ in store.pending_events if t == "run.failed"),
            None,
        )
        final_usage = {
            "calls": ctx.budget.used_calls,
            "tokens_in": ctx.budget.used_tokens,
            "tokens_out": 0,
            "est_cost_usd": 0.0,
        }

        effective_lease_check = lease_check
        if effective_lease_check is None and queue is not None:
            async def _queue_lease_check() -> bool:
                return bool(await queue.refresh_lock(job.id, attempt=job.attempts))
            effective_lease_check = _queue_lease_check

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

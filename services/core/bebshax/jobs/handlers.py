"""Job handlers bridging the Postgres job queue to BebshaX's ResearchRunner."""

from __future__ import annotations

import os
from functools import partial
from typing import Any, Awaitable, Callable

from langgraph.checkpoint.memory import InMemorySaver
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from bebshax.agents.fake_llm import FakeLLM
from bebshax.agents.ports import FakePublishGate, MemoryStore
from bebshax.agents.runner import ResearchRunner
from bebshax.agents.runtime import Deps
from bebshax.data.models.runs import Run
from bebshax.domain.runs.dispatch import EXECUTE_JOB_KIND, PLAN_JOB_KIND, REPLAY_JOB_KIND
from bebshax.domain.runs.store import PostgresRunStore, cancel_run_in_worker
from bebshax.jobs.queue import Job
from bebshax.jobs.run_execute import run_execute_job
from bebshax.jobs.run_replay import run_replay_job
from bebshax.llm import Budget, Gateway, GatewayConfig, Mode, Route, RunContext, Tier
from bebshax.tools.fakes import FakeTools

DEFAULT_JOB_KIND = "research.run"

CancelCheck = Callable[[], Awaitable[bool]]
JobHandler = Callable[..., Awaitable[dict[str, Any] | None]]

DEFAULT_STUDY: dict[str, Any] = {
    "title": "Dhaka D2C subscription validation",
    "decision_question": "Should we launch a monthly subscription bundle in Dhaka?",
    "context": "Early-stage Bangladeshi consumer brand testing pricing and retention.",
    "scenarios": [
        {
            "id": "scn_A",
            "label": "A: Monthly bundle",
            "description": "BDT 999/month subscription with free delivery inside Dhaka.",
        },
        {
            "id": "scn_B",
            "label": "B: Pay-per-order",
            "description": "BDT 1,150 single purchase with BDT 80 delivery fee.",
        },
    ],
    "market": "Bangladesh",
}


def build_fake_gateway(fake_llm: FakeLLM | None = None) -> Gateway:
    """Build an in-process FAKE-mode LLM gateway requiring no API keys."""
    cfg = GatewayConfig()
    for tier in Tier:
        cfg.routes[(Mode.FAKE, tier)] = [Route("fake", f"fake-{tier.value}")]
    return Gateway(config=cfg, providers={"fake": (fake_llm or FakeLLM()).provider()})


def _normalize_study(raw: Any) -> dict[str, Any]:
    if not isinstance(raw, dict):
        return dict(DEFAULT_STUDY)
    study = dict(DEFAULT_STUDY)
    for key in ("title", "decision_question", "context", "scenarios", "market"):
        if raw.get(key) is not None:
            study[key] = raw[key]
    return study


async def run_research_job(
    job: Job,
    is_cancelled: CancelCheck | None = None,
) -> dict[str, Any]:
    """Execute a research study through ResearchRunner in FAKE mode.

    Preserves every claim's provenance label (EVIDENCE / SYNTHETIC / ASSUMPTION / REPLAY)
    exactly as produced by the agent core.
    """
    from bebshax.jobs.worker import JobCancelledError

    async def _check_cancelled() -> None:
        if is_cancelled is not None and await is_cancelled():
            raise JobCancelledError(f"Job {job.id} cancelled")

    await _check_cancelled()

    payload = job.payload or {}
    mode_name = str(payload.get("mode") or os.environ.get("BEBSHAX_MODE", "FAKE")).upper()
    if mode_name != Mode.FAKE.value:
        raise ValueError(f"Only FAKE mode is supported by the job worker right now (got {mode_name!r})")

    mode = Mode.FAKE
    run_id = str(job.run_id or payload.get("run_id") or f"run_{job.id.hex[:12]}")
    workspace_id = str(payload.get("workspace_id") or "ws_default")
    lang = str(payload.get("lang") or "en")
    seed = int(payload.get("seed", 42))
    persona_pack = str(payload.get("persona_pack") or "bn_in_proxy")
    auto_approve = bool(payload.get("auto_approve", True))
    study = _normalize_study(payload.get("study"))

    store = MemoryStore()
    store.register_run(run_id, mode.value)
    ctx = RunContext(run_id=run_id, mode=mode, budget=Budget(max_calls=400, max_tokens=2_000_000))

    async def _forward_gateway_event(type_: str, event_payload: dict[str, Any]) -> None:
        # Gateway events (model.degraded, BR-11) must reach the run's event stream, never be silent.
        await store.emit(run_id, type_, None, event_payload, f"{type_}:{sorted(event_payload.items())}")

    ctx.on_event = _forward_gateway_event
    deps = Deps(
        run_id=run_id,
        workspace_id=workspace_id,
        gateway=build_fake_gateway(),
        llm_ctx=ctx,
        tools=FakeTools(store).registry(),
        store=store,
        data=store,
        gate=FakePublishGate(),
    )
    runner = ResearchRunner(deps, InMemorySaver())

    outcome = await runner.start(
        {
            "mode": mode.value,
            "seed": seed,
            "lang": lang,
            "persona_pack": persona_pack,
            "study": study,
        }
    )
    await _check_cancelled()
    if auto_approve and outcome.status == "AWAITING_APPROVAL":
        outcome = await runner.approve()
    await _check_cancelled()

    claims = await store.claims(run_id)
    syn = await store.get_step(run_id, "synthesizer")
    brief = syn["update"]["draft"] if syn and isinstance(syn.get("update"), dict) else None
    failure = next(
        (e["payload"].get("failure") for e in store.events.get(run_id, []) if e.get("type") == "run.failed"),
        None,
    )

    result: dict[str, Any] = {
        "run_id": run_id,
        "mode": mode.value,
        "status": outcome.status,
        "degraded": ctx.degraded,
        "calls": ctx.budget.used_calls,
        "events_count": len(store.events.get(run_id, [])),
        "claims": claims,
    }
    if brief is not None:
        result["brief"] = brief
    if failure is not None:
        result["failure"] = failure
    return result


async def run_plan_job(
    job: Job,
    is_cancelled: CancelCheck | None = None,
    *,
    session_factory: async_sessionmaker[AsyncSession] | None = None,
    checkpointer: Any = None,
    dsn: str | None = None,
    fake_llm: FakeLLM | None = None,
    queue: Any = None,
    lease_check: Callable[[], Awaitable[bool]] | None = None,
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
        if run["status"] != "PLANNING":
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
        deps = Deps(
            run_id=run_id,
            workspace_id=workspace_id,
            gateway=build_fake_gateway(fake_llm),
            llm_ctx=ctx,
            tools=FakeTools(mem_data).registry(),
            store=store,  # type: ignore[arg-type]
            data=mem_data,
            gate=FakePublishGate(),
        )
        snap = run["study_snapshot"]
        initial_state = {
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

        if checkpointer is not None:
            outcome = await ResearchRunner(deps, checkpointer).start(initial_state)
        elif dsn:
            from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver

            async with AsyncPostgresSaver.from_conn_string(dsn) as saver:
                await saver.setup()
                outcome = await ResearchRunner(deps, saver).start(initial_state)
        else:
            outcome = await ResearchRunner(deps, InMemorySaver()).start(initial_state)

        plan_step = await store.get_step(run_id, "planner:v1")
        plan_data = plan_step["update"]["plan"] if plan_step and isinstance(plan_step.get("update"), dict) else None
        plan_ver = plan_step["update"].get("plan_version", 1) if plan_step and isinstance(plan_step.get("update"), dict) else None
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
                plan=plan_data,
                plan_version=plan_ver,
                usage=final_usage,
                degraded=ctx.degraded,
                failure=failure_data,
                lease_check=effective_lease_check,
            )

    return {"run_id": run_id, "status": final_status}


def default_handlers(
    session_factory: async_sessionmaker[AsyncSession] | None = None,
    dsn: str | None = None,
    queue: Any = None,
) -> dict[str, JobHandler]:
    handlers: dict[str, JobHandler] = {DEFAULT_JOB_KIND: run_research_job}
    if session_factory is not None:
        handlers[PLAN_JOB_KIND] = partial(run_plan_job, session_factory=session_factory, dsn=dsn, queue=queue)
        handlers[EXECUTE_JOB_KIND] = partial(run_execute_job, session_factory=session_factory, dsn=dsn, queue=queue)
        handlers[REPLAY_JOB_KIND] = partial(run_replay_job, session_factory=session_factory, queue=queue)
    return handlers

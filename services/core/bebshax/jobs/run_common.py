"""Shared worker runtime, gateway, initial-state, and lease-check helpers for Run jobs."""

from __future__ import annotations

from contextlib import asynccontextmanager
from typing import Any, Awaitable, Callable

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from bebshax.agents.fake_llm import FakeLLM
from bebshax.agents.ports import FakePublishGate, MemoryStore
from bebshax.agents.runtime import Deps
from bebshax.domain.runs.progress import DurableRunStore
from bebshax.domain.runs.store import PostgresRunStore
from bebshax.jobs.queue import Job, JobQueue
from bebshax.jobs.live_tools import build_live_gateway, build_live_tools
from bebshax.jobs.run_artifacts import FakeRunArtifacts
from bebshax.llm import Budget, Gateway, GatewayConfig, Mode, Route, RunContext, Tier
from bebshax.tools.fakes import FakeTools

LeaseCheck = Callable[[], Awaitable[bool]]
CancelCheck = Callable[[], Awaitable[bool]]


def build_fake_gateway(fake_llm: FakeLLM | None = None) -> Gateway:
    """Build an in-process FAKE-mode LLM gateway requiring no API keys."""
    cfg = GatewayConfig()
    for tier in Tier:
        cfg.routes[(Mode.FAKE, tier)] = [Route("fake", f"fake-{tier.value}")]
    return Gateway(config=cfg, providers={"fake": (fake_llm or FakeLLM()).provider()})


def build_queue_lease_check(
    job: Job,
    *,
    queue: Any = None,
    session: AsyncSession | None = None,
    lease_check: LeaseCheck | None = None,
) -> LeaseCheck | None:
    """Return the explicit lease check or a queue.refresh_lock wrapper when a queue is provided."""
    if lease_check is not None or queue is None:
        return lease_check

    async def _queue_lease_check() -> bool:
        if session is not None and isinstance(queue, JobQueue):
            return await queue.fence_lease(session, job.id, job.attempts)
        return bool(await queue.refresh_lock(job.id, attempt=job.attempts))

    return _queue_lease_check


@asynccontextmanager
async def postgres_checkpointer(dsn: str):
    from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
    from psycopg import AsyncConnection

    async with AsyncPostgresSaver.from_conn_string(dsn) as saver:
        # Only one connection may apply checkpoint migrations at a time.
        conn = saver.conn
        assert isinstance(conn, AsyncConnection)
        await conn.execute("SELECT pg_advisory_lock(711235930)")
        try:
            await saver.setup()
        finally:
            await conn.execute("SELECT pg_advisory_unlock(711235930)")
        yield saver


def build_initial_state(run: dict[str, Any], *, mode_name: str) -> dict[str, Any]:
    """Build ResearchRunner initial_state from a Run row's pinned study_snapshot."""
    snap = run["study_snapshot"]
    ready_source_ids = list(snap.get("ready_source_ids") or [])
    pack = snap.get("pack")
    pack_version = pack.get("version") if isinstance(pack, dict) else None

    study: dict[str, Any] = {
        "version": snap.get("version"),
        "title": snap["title"],
        "decision_question": snap["decision_question"],
        "context": snap.get("context") or "",
        "market": snap["market"],
        "scenarios": snap["scenarios"],
        "ready_source_ids": ready_source_ids,
    }
    state: dict[str, Any] = {
        "mode": mode_name,
        "seed": int(run["seed"]),
        "lang": snap["lang"],
        "persona_pack": snap["persona_pack"],
        "ready_source_ids": ready_source_ids,
        "study": study,
    }
    if pack is not None:
        state["pack"] = pack
        study["pack"] = pack
    if pack_version is not None:
        state["persona_pack_version"] = int(pack_version)
        study["persona_pack_version"] = int(pack_version)
    return state


def build_usage_dict(ctx: RunContext) -> dict[str, Any]:
    """Serialize cumulative RunContext budget counters into Run.usage shape."""
    return {
        "calls": ctx.budget.used_calls,
        "tokens_in": ctx.budget.used_tokens,
        "tokens_out": 0,
        "est_cost_usd": 0.0,
    }


def build_worker_runtime(
    session: AsyncSession,
    run: dict[str, Any],
    *,
    workspace_id: str,
    run_id: str,
    mode_name: str,
    fake_llm: FakeLLM | None = None,
    gate: Any = None,
    durable: bool = False,
    lease_check: LeaseCheck | None = None,
    sessions: async_sessionmaker[AsyncSession] | None = None,
) -> tuple[RunContext, PostgresRunStore, Deps]:
    """Wire Budget, RunContext, PostgresRunStore, and Deps for run.plan / run.execute workers."""
    budget_cfg = run["budget"]
    usage_cfg = run["usage"]
    budget = Budget(
        max_calls=int(budget_cfg["max_calls"]),
        max_tokens=int(budget_cfg["max_tokens"]),
        used_calls=int(usage_cfg.get("calls", 0)),
        used_tokens=int(usage_cfg.get("tokens_in", 0)) + int(usage_cfg.get("tokens_out", 0)),
    )
    live = mode_name == Mode.LIVE.value
    if live and sessions is None:
        raise ValueError("LIVE runs need a session factory for evidence search")
    ctx = RunContext(
        run_id=run_id, mode=Mode.LIVE if live else Mode.FAKE, budget=budget, degraded=bool(run.get("degraded"))
    )
    store_args = dict(
        workspace_id=workspace_id,
        run_id=run_id,
        mode=mode_name,
        initial_status=run["status"],
    )
    store: PostgresRunStore
    data: MemoryStore
    if durable:
        store = DurableRunStore(session, lease_check=lease_check, **store_args)
        budget.persist = store.save_usage
        data = FakeRunArtifacts(run_id, store, run.get("fake_artifacts") or {})
    else:
        store = PostgresRunStore(session, **store_args)
        data = MemoryStore()

    snapshot = run["study_snapshot"]
    pack = snapshot.get("pack") or {}
    slug = pack.get("slug") or snapshot["persona_pack"]
    version = pack.get("version", "fake")
    if live:
        registry = build_live_tools(sessions, data, slug=slug, ctx=ctx)  # type: ignore[arg-type]
        gateway = build_live_gateway()
    else:
        tools = FakeTools(data, pack_id=f"{slug}@{version}")
        if slug == "usa":
            tools.region_label = "United States (synthetic fixture)"
            tools.first_language = "English"
        registry = tools.registry()
        gateway = build_fake_gateway(fake_llm)

    async def _forward_gateway_event(type_: str, event_payload: dict[str, Any]) -> None:
        await store.emit(run_id, type_, None, event_payload, f"{type_}:{sorted(event_payload.items())}")

    ctx.on_event = _forward_gateway_event
    deps = Deps(
        run_id=run_id,
        workspace_id=workspace_id,
        gateway=gateway,
        llm_ctx=ctx,
        tools=registry,
        store=store,  # type: ignore[arg-type]
        data=data,
        gate=gate if gate is not None else FakePublishGate(),
        retry_internal_errors=durable,
    )
    return ctx, store, deps

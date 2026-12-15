"""Job handlers bridging the Postgres job queue to BebshaX's ResearchRunner."""

from __future__ import annotations

import os
from functools import partial
from typing import Any, Awaitable, Callable

from langgraph.checkpoint.memory import InMemorySaver
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from bebshax.domain.projection import PROJECTION_JOB_KIND, run_projection_job
from bebshax.agents.ports import FakePublishGate, MemoryStore
from bebshax.agents.runner import ResearchRunner
from bebshax.agents.runtime import Deps
from bebshax.domain.runs.dispatch import EXECUTE_JOB_KIND, PLAN_JOB_KIND, REPLAY_JOB_KIND
from bebshax.domain.runs.store import LeaseLostError
from bebshax.domain.sources.dispatch import SOURCE_INGEST_JOB_KIND
from bebshax.domain.sources.embedding import EvidenceEmbeddings
from bebshax.domain.sources.embedding_jobs import SOURCE_EMBED_JOB_KIND, embed_source_job
from bebshax.domain.sources.ingestion import ingest_source
from bebshax.jobs.queue import Job, JobQueue
from bebshax.jobs.run_common import CancelCheck, build_fake_gateway
from bebshax.jobs.run_execute import run_execute_job
from bebshax.jobs.run_plan import run_plan_job
from bebshax.jobs.run_replay import run_replay_job
from bebshax.llm import Budget, Mode, RunContext
from bebshax.tools.fakes import FakeTools

DEFAULT_JOB_KIND = "research.run"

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


def _source_lease_fence(job: Job, queue: JobQueue) -> Callable[[AsyncSession], Awaitable[None]]:
    async def fence(session: AsyncSession) -> None:
        if not await queue.fence_lease(session, job.id, job.attempts):
            raise LeaseLostError("Source job lease lost")

    return fence


async def _ingest_source_job(
    job: Job,
    *,
    session_factory: async_sessionmaker[AsyncSession],
    queue: JobQueue,
) -> dict[str, str]:
    return await ingest_source(job.payload, session_factory=session_factory, fence=_source_lease_fence(job, queue))


async def _embed_source_job(
    job: Job,
    *,
    session_factory: async_sessionmaker[AsyncSession],
    queue: JobQueue,
    embeddings: EvidenceEmbeddings | None,
) -> dict[str, str]:
    return await embed_source_job(
        job.payload,
        session_factory=session_factory,
        fence=_source_lease_fence(job, queue),
        embeddings=embeddings,
    )


def default_handlers(
    session_factory: async_sessionmaker[AsyncSession] | None = None,
    dsn: str | None = None,
    queue: Any = None,
    source_embeddings: EvidenceEmbeddings | None = None,
) -> dict[str, JobHandler]:
    handlers: dict[str, JobHandler] = {DEFAULT_JOB_KIND: run_research_job}
    if session_factory is not None:
        handlers[PLAN_JOB_KIND] = partial(run_plan_job, session_factory=session_factory, dsn=dsn, queue=queue)
        handlers[EXECUTE_JOB_KIND] = partial(run_execute_job, session_factory=session_factory, dsn=dsn, queue=queue)
        handlers[REPLAY_JOB_KIND] = partial(run_replay_job, session_factory=session_factory, queue=queue)
        handlers[PROJECTION_JOB_KIND] = partial(run_projection_job, session_factory=session_factory)
        if queue is not None:
            handlers[SOURCE_EMBED_JOB_KIND] = partial(
                _embed_source_job,
                session_factory=session_factory,
                queue=queue,
                embeddings=source_embeddings,
            )
            handlers[SOURCE_INGEST_JOB_KIND] = partial(
                _ingest_source_job,
                session_factory=session_factory,
                queue=queue,
            )
    return handlers

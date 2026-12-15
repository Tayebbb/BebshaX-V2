"""EV-06 chaos (08 §6, FR-12): kill-worker resume, provider 429/timeout injection, demo fault flag.

Runs in-process against the public ResearchRunner with a shared checkpointer, standing in for
"worker process dies, another worker leases the job and resumes". The Postgres lease-expiry
reclaim itself is covered by services/core/tests/integration (INF-05). DB restart and the real
PostgresSaver path need BE-01 run_step/run_event tables (Pantha) and are not covered yet.
"""

from __future__ import annotations

import asyncio
from collections import Counter

import pytest
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command

from bebshax.jobs.faults import FAULT_EVENT, FaultFlag
from bebshax.llm.types import FailureKind
from evals.harness.core import Faults, fake_gateway, load_golden, make_runner, run_study

G4BN = load_golden({"G4-bn"})[0]
INITIAL = {
    "mode": "FAKE",
    "seed": 42,
    "lang": "bn",
    "persona_pack": "bn_in_proxy",
    "study": {k: G4BN[k] for k in ("title", "decision_question", "context", "scenarios", "market")},
}


def ok_calls_by_step(gw):
    return Counter(r.step_key for r in gw.recorder.records if r.status == "ok" and not r.cache_hit)


class WorkerKilled(BaseException):
    """BaseException so no node or gateway handler can swallow it, like SIGKILL."""


KNOWN_RESUME_BUG = pytest.mark.xfail(
    strict=True,
    reason="FOUND BY EV-06: a crash during the first post-approval superstep (model calls 1-3, the Evidence "
    "Analyst's search loop running beside select_panel) resumes to a graph end with the run stuck in "
    "RUNNING and no terminal event. Agents/runner (Samprity, FR-12). Remove this mark when fixed.",
)


@pytest.mark.parametrize(
    "kill_at", [pytest.param(1, marks=KNOWN_RESUME_BUG), pytest.param(3, marks=KNOWN_RESUME_BUG), 4, 20, 60, 120]
)
def test_kill_worker_mid_run_then_resume_has_no_duplicate_model_calls(kill_at):
    gw, saver = fake_gateway(), InMemorySaver()
    runner, store, _ = make_runner("run_KILL", gateway=gw, saver=saver)
    assert asyncio.run(runner.start(INITIAL)).status == "AWAITING_APPROVAL"
    fake = gw.providers["fake"]
    real, n = fake.generate, {"i": 0}

    async def dying(model, req):
        n["i"] += 1
        if n["i"] == kill_at:
            raise WorkerKilled
        return await real(model, req)

    fake.generate = dying
    with pytest.raises(WorkerKilled):
        asyncio.run(
            runner.app.ainvoke(Command(resume={"approved": True}), runner.config, context=runner.d, durability="sync")
        )
    fake.generate = real
    # A fresh worker (new runner, same store + checkpointer) picks the run up.
    runner2, _, _ = make_runner("run_KILL", gateway=gw, saver=saver, store=store)
    assert asyncio.run(runner2.resume()).status == "PUBLISHED"

    clean = asyncio.run(run_study(G4BN, run_id="run_CLEAN"))
    assert ok_calls_by_step(gw) == ok_calls_by_step(clean.gateway), "a completed step's model call was repeated"
    types = [e["type"] for e in store.events["run_KILL"]]
    assert types.count("brief.published") == 1 and types.count("plan.ready") == 1


@pytest.mark.parametrize("kind", [FailureKind.RATE_LIMIT, FailureKind.TIMEOUT])
def test_transient_provider_errors_are_retried_without_failover(kind):
    faults = Faults(fail=kind, match="persona_respondent", after=3, count=2)
    r = asyncio.run(run_study(G4BN, gateway=fake_gateway(faults=faults, secondary=True)))
    assert r.status == "PUBLISHED" and not r.degraded and faults.injected == 2
    assert not any(e["type"] == "model.degraded" for e in r.events)


@pytest.mark.parametrize("kind", [FailureKind.RATE_LIMIT, FailureKind.TIMEOUT])
def test_persistent_provider_errors_fail_over_and_are_badged(kind):
    faults = Faults(fail=kind, match="persona_respondent", after=3)
    r = asyncio.run(run_study(G4BN, gateway=fake_gateway(faults=faults, secondary=True)))
    assert r.status == "PUBLISHED" and r.degraded
    assert [e["payload"]["reason"] for e in r.events if e["type"] == "model.degraded"] == [kind.value]


def test_demo_fault_flag_injects_audited_failover():
    flag = FaultFlag.from_env({"BEBSHAX_FAULT_FLAG": "1", "BEBSHAX_ENV": "staging"})
    gw, saver = fake_gateway(secondary=True), InMemorySaver()
    runner, store, ctx = make_runner("run_FLAG", gateway=gw, saver=saver)
    assert asyncio.run(runner.start(INITIAL)).status == "AWAITING_APPROVAL"

    async def emit(t, p):
        await store.emit("run_FLAG", t, None, p)

    asyncio.run(flag.arm("run_FLAG", actor_id="usr_admin", actor_is_admin=True, emit=emit, calls=20))
    gw.providers["fake"] = flag.wrap(gw.providers["fake"], "run_FLAG")
    assert asyncio.run(runner.approve()).status == "PUBLISHED"
    types = [e["type"] for e in store.events["run_FLAG"]]
    assert ctx.degraded
    assert types.index(FAULT_EVENT) < types.index("model.degraded"), "the injection is audited before it fires"


def test_fault_flag_off_by_default():
    assert not FaultFlag.from_env({}).enabled

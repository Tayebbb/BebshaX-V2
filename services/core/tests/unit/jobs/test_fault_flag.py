"""EV-06 fault flag: off by default, env-gated, admin-only, audited before it fires."""

from __future__ import annotations

import asyncio

import pytest

from bebshax.jobs.faults import FAULT_EVENT, FaultFlag, FaultFlagRefused
from bebshax.llm.types import FailureKind, ProviderError


class Inner:
    name = "gemini"

    def __init__(self):
        self.calls = 0

    async def generate(self, model, req):
        self.calls += 1
        return "ok"

    async def embed(self, model, texts):
        return "emb"


def events():
    log = []

    async def emit(t, p):
        log.append((t, p))

    return log, emit


@pytest.mark.parametrize(
    "env",
    [
        {},
        {"BEBSHAX_FAULT_FLAG": "0"},
        {"BEBSHAX_FAULT_FLAG": "yes"},
        {"BEBSHAX_FAULT_FLAG": "1", "BEBSHAX_ENV": "production"},
    ],
)
def test_disabled_by_default_and_in_production(env):
    flag = FaultFlag.from_env(env)
    log, emit = events()
    with pytest.raises(FaultFlagRefused):
        asyncio.run(flag.arm("run_1", actor_id="usr_a", actor_is_admin=True, emit=emit))
    assert log == []


def test_production_needs_explicit_second_switch():
    assert FaultFlag.from_env(
        {"BEBSHAX_FAULT_FLAG": "1", "BEBSHAX_ENV": "production", "BEBSHAX_FAULT_FLAG_ALLOW_PROD": "1"}
    ).enabled
    assert FaultFlag.from_env({"BEBSHAX_FAULT_FLAG": "1", "BEBSHAX_ENV": "staging"}).enabled


def test_non_admin_refused_and_nothing_armed():
    flag = FaultFlag(enabled=True)
    log, emit = events()
    with pytest.raises(FaultFlagRefused):
        asyncio.run(flag.arm("run_1", actor_id="usr_b", actor_is_admin=False, emit=emit))
    assert log == [] and not flag.armed("run_1")


def test_armed_flag_is_audited_then_fails_exactly_n_calls_for_that_run_only():
    flag = FaultFlag(enabled=True)
    log, emit = events()
    asyncio.run(
        flag.arm("run_1", actor_id="usr_admin", actor_is_admin=True, emit=emit, kind=FailureKind.TIMEOUT, calls=2)
    )
    assert log == [(FAULT_EVENT, {"kind": "TIMEOUT", "calls": 2, "actor_id": "usr_admin"})]
    inner = Inner()
    p, other = flag.wrap(inner, "run_1"), flag.wrap(inner, "run_2")
    assert asyncio.run(other.generate("m", None)) == "ok"
    for _ in range(2):
        with pytest.raises(ProviderError) as e:
            asyncio.run(p.generate("m", None))
        assert e.value.kind is FailureKind.TIMEOUT
    assert asyncio.run(p.generate("m", None)) == "ok"
    assert inner.calls == 2 and p.name == "gemini"


def test_audit_failure_means_not_armed():
    flag = FaultFlag(enabled=True)

    async def broken(t, p):
        raise RuntimeError("db down")

    with pytest.raises(RuntimeError):
        asyncio.run(flag.arm("run_1", actor_id="a", actor_is_admin=True, emit=broken))
    assert not flag.armed("run_1")


@pytest.mark.parametrize("kw", [{"kind": FailureKind.AUTH}, {"calls": 0}, {"calls": 51}])
def test_rejects_unsafe_arguments(kw):
    log, emit = events()
    with pytest.raises(ValueError):
        asyncio.run(FaultFlag(enabled=True).arm("run_1", actor_id="a", actor_is_admin=True, emit=emit, **kw))

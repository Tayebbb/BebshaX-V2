"""AI-02 acceptance: failover sets degraded; budget exceeded raises; every call recorded;
8 failure kinds mapped. Plus repair, cache, breaker and mode rules. No network: FAKE providers."""
from __future__ import annotations

import asyncio
import json
from pathlib import Path

import pytest

from bebshax.llm import (
    Budget, BudgetExceeded, FailureKind as K, Gateway, GatewayConfig, InvalidOutput, Mode, ModelRequest,
    ProviderError, ProviderUnavailable, ReplayModeError, Route, RunContext, Tier,
)
from bebshax.llm.config import BreakerPolicy, Price, from_env
from bebshax.llm.providers.fake import FakeProvider

REPO = Path(__file__).resolve().parents[5]
PANEL_SCHEMA = json.loads((REPO / "contracts/agent/panel_response.schema.json").read_text(encoding="utf-8"))
GOOD = {"answers": [{"question_id": "q1", "likert": 4}]}


def run(coro):
    return asyncio.run(coro)


class Clock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


def make(primary=None, secondary=None, ollama=None, fake=None, **cfg):
    primary = primary or FakeProvider(name="gemini", default=GOOD)
    secondary = secondary or FakeProvider(name="secondary", default=GOOD)
    ollama = ollama or FakeProvider(name="ollama", default=GOOD)
    fake = fake or FakeProvider(name="fake", default=GOOD)
    config = GatewayConfig(**cfg)
    for tier in Tier:
        config.routes[(Mode.LIVE, tier)] = [Route("gemini", f"g-{tier.value}"), Route("secondary", f"s-{tier.value}")]
        config.routes[(Mode.LOCAL, tier)] = [Route("ollama", f"o-{tier.value}")]
        config.routes[(Mode.FAKE, tier)] = [Route("fake", f"f-{tier.value}")]
    sleeps = []

    async def no_sleep(s):
        sleeps.append(s)

    gw = Gateway(config=config, providers={"gemini": primary, "secondary": secondary, "ollama": ollama, "fake": fake},
                 sleep=no_sleep, rand=lambda: 0.0)
    gw._sleeps = sleeps
    return gw, primary, secondary


def ctx(mode=Mode.LIVE, max_calls=100, max_tokens=10**7, allow_failover=True, events=None, deadline=None, clock=None):
    async def sink(t, p):
        if events is not None:
            events.append((t, p))

    b = Budget(max_calls=max_calls, max_tokens=max_tokens, deadline_at=deadline)
    if clock:
        b.clock = clock
    return RunContext(run_id="run_T1", mode=mode, budget=b, allow_failover=allow_failover, on_event=sink)


def req(prompt_id="critic@1", schema=PANEL_SCHEMA, **kw):
    return ModelRequest(tier=Tier.REASONING, prompt_id=prompt_id, schema=schema,
                        messages=({"role": "user", "content": "hello"},), step_key="s1", **kw)


# ---------- happy path and recording ----------

def test_structured_call_returns_parsed_data_and_is_recorded():
    gw, p, _ = make()
    c = ctx()
    res = run(gw.generate(req(), c))
    assert res.data == GOOD and res.provider == "gemini" and not res.degraded
    [rec] = gw.recorder.records
    assert (rec.status, rec.prompt_id, rec.step_key, rec.run_id, rec.provider) == ("ok", "critic@1", "s1", "run_T1", "gemini")
    assert c.budget.used_calls == 1 and c.budget.used_tokens == rec.tokens_in + rec.tokens_out


def test_every_attempt_is_recorded_including_failures():
    gw, p, s = make()
    p.fail_next(K.SERVER, K.SERVER, K.SERVER)
    run(gw.generate(req(), ctx()))
    statuses = [(r.provider, r.status, r.failure_kind) for r in gw.recorder.records]
    assert statuses == [("gemini", "error", K.SERVER)] * 3 + [("secondary", "ok", None)]
    assert len(gw.recorder.records) == len(p.calls) + len(s.calls)


def test_cost_estimate_uses_price_table_when_configured():
    gw, *_ = make(prices={"g-reasoning": Price(1_000_000, 2_000_000)})
    run(gw.generate(req(), ctx()))
    r = gw.recorder.records[0]
    assert r.est_cost_micros == r.tokens_in + 2 * r.tokens_out


def test_unpriced_model_records_no_cost_instead_of_guessing():
    gw, *_ = make()
    run(gw.generate(req(), ctx()))
    assert gw.recorder.records[0].est_cost_micros is None


# ---------- retry, failover, degraded ----------

def test_rate_limit_retries_same_provider_without_degrading():
    gw, p, s = make()
    p.fail_next(K.RATE_LIMIT)
    c = ctx()
    res = run(gw.generate(req(), c))
    assert res.provider == "gemini" and not c.degraded and len(s.calls) == 0
    assert gw._sleeps == [0.25]  # base 0.5 * jitter floor 0.5


def test_failover_sets_degraded_and_emits_event_once():
    gw, p, _ = make()
    p.fail_next(*[K.SERVER] * 6)
    events = []
    c = ctx(events=events)
    r1 = run(gw.generate(req(), c))
    r2 = run(gw.generate(req(), c))
    assert r1.provider == r2.provider == "secondary"
    assert c.degraded and r1.degraded
    assert events == [("model.degraded", {"from_provider": "gemini", "to_provider": "secondary", "reason": "SERVER"})]
    assert all(r.degraded for r in gw.recorder.records if r.provider == "secondary")


def test_quota_and_auth_fail_over_without_retrying():
    for kind in (K.QUOTA, K.AUTH):
        gw, p, s = make()
        p.fail_next(kind)
        res = run(gw.generate(req(), ctx()))
        assert res.provider == "secondary" and len(p.calls) == 1 and gw._sleeps == []


def test_no_failover_when_run_policy_forbids_it():
    gw, p, s = make()
    p.fail_next(K.TIMEOUT, K.TIMEOUT, K.TIMEOUT)
    c = ctx(allow_failover=False)
    with pytest.raises(ProviderUnavailable) as e:
        run(gw.generate(req(), c))
    assert e.value.kind is K.TIMEOUT and len(s.calls) == 0 and not c.degraded


def test_all_providers_down_raises_provider_unavailable():
    gw, p, s = make()
    p.fail_next(*[K.SERVER] * 3)
    s.fail_next(*[K.SERVER] * 3)
    with pytest.raises(ProviderUnavailable):
        run(gw.generate(req(), ctx()))


@pytest.mark.parametrize("kind", [K.SAFETY_BLOCK, K.CONTEXT_LENGTH])
def test_prompt_problems_neither_retry_nor_fail_over(kind):
    gw, p, s = make()
    p.fail_next(kind)
    with pytest.raises(ProviderError) as e:
        run(gw.generate(req(), ctx()))
    assert e.value.kind is kind and len(p.calls) == 1 and len(s.calls) == 0


# ---------- structured output repair ----------

def test_repair_reports_independent_schema_errors_together():
    from dataclasses import replace

    from bebshax.llm.gateway import _BadOutput

    gateway = Gateway(config=GatewayConfig(), providers={})
    request = replace(req(), schema={
        "type": "object",
        "required": ["hypotheses", "questions"],
        "additionalProperties": False,
        "properties": {"hypotheses": {}, "questions": {}},
    })
    with pytest.raises(_BadOutput) as error:
        gateway._parse(request, '{"ResearchPlan": {}}')
    assert "'hypotheses' is a required property" in str(error.value)
    assert "'questions' is a required property" in str(error.value)
    assert "Additional properties" in str(error.value)

def test_repair_reports_invalid_identifier_patterns_at_each_path():
    from dataclasses import replace

    from bebshax.llm.gateway import _BadOutput

    gateway = Gateway(config=GatewayConfig(), providers={})
    request = replace(req(), schema={
        "type": "object",
        "properties": {
            "hypothesis_id": {"pattern": "^h[0-9]{1,2}$"},
            "question_id": {"pattern": "^q[0-9]{1,2}$"},
        },
    })
    with pytest.raises(_BadOutput) as error:
        gateway._parse(request, '{"hypothesis_id":"H1","question_id":"q১"}')
    assert "hypothesis_id:" in str(error.value)
    assert "question_id:" in str(error.value)

def test_one_repair_then_success():
    gw, p, _ = make()
    p.fail_next("invalid")
    res = run(gw.generate(req(), ctx()))
    assert res.data == GOOD and res.repairs == 1
    assert [r.status for r in gw.recorder.records] == ["invalid_output", "ok"]
    repair_msgs = p.calls[1][1].messages
    assert repair_msgs[-1]["role"] == "user" and "not valid for this task" in repair_msgs[-1]["content"]


def test_invalid_after_allowed_repairs_raises_and_never_coerces():
    gw, p, _ = make()
    p.fail_next("invalid", "invalid")
    with pytest.raises(InvalidOutput):
        run(gw.generate(req(), ctx()))
    assert len(p.calls) == 2


def test_planner_may_get_two_repairs():
    gw, p, _ = make()
    p.fail_next("invalid", "invalid")
    res = run(gw.generate(req(prompt_id="planner@1"), ctx(), max_repairs=2))
    assert res.repairs == 2


def test_schema_violation_is_caught_not_just_bad_json():
    gw, p, _ = make(primary=FakeProvider(name="gemini", default={"answers": [{"question_id": "q1", "likert": 9}]}))
    with pytest.raises(InvalidOutput):
        run(gw.generate(req(), ctx()))


# ---------- budget ----------

def test_budget_exceeded_raises_before_calling_the_provider():
    gw, p, _ = make()
    c = ctx(max_calls=1)
    run(gw.generate(req(), c))
    with pytest.raises(BudgetExceeded) as e:
        run(gw.generate(req(), c))
    assert e.value.reason == "calls" and len(p.calls) == 1


def test_token_budget_and_deadline():
    gw, *_ = make()
    with pytest.raises(BudgetExceeded) as e:
        run(gw.generate(req(), ctx(max_tokens=10)))
    assert e.value.reason == "tokens"
    clk = Clock()
    with pytest.raises(BudgetExceeded) as e:
        run(gw.generate(req(), ctx(deadline=clk.t - 1, clock=clk)))
    assert e.value.reason == "deadline"


def test_concurrent_fan_out_cannot_overshoot_the_call_budget():
    gw, p, _ = make()
    c = ctx(max_calls=3)

    async def fan():
        return await asyncio.gather(*[gw.generate(req(), c) for _ in range(6)], return_exceptions=True)

    out = run(fan())
    assert sum(isinstance(o, BudgetExceeded) for o in out) == 3
    assert len(p.calls) == 3 and c.budget.used_calls == 3


def test_failed_attempts_count_against_the_call_budget():
    gw, p, _ = make()
    p.fail_next(K.SERVER)
    c = ctx()
    run(gw.generate(req(), c))
    assert c.budget.used_calls == 2


# ---------- cache ----------

def test_cache_hit_at_temperature_zero_is_recorded_and_free():
    gw, p, _ = make()
    c = ctx()
    run(gw.generate(req(cache=True), c))
    res = run(gw.generate(req(cache=True), c))
    assert res.cache_hit and len(p.calls) == 1 and c.budget.used_calls == 1
    assert gw.recorder.records[-1].cache_hit and gw.recorder.records[-1].est_cost_micros == 0


def test_persona_sampling_is_never_cached():
    gw, *_ = make()
    with pytest.raises(ValueError, match="never be cached"):
        run(gw.generate(req(prompt_id="persona_respondent@1", cache=True), ctx()))


def test_caching_a_sampled_call_is_refused():
    gw, *_ = make()
    with pytest.raises(ValueError, match="temperature-0"):
        run(gw.generate(req(cache=True, temperature=0.7), ctx()))


def test_degraded_answers_are_not_cached():
    gw, p, s = make()
    p.fail_next(*[K.SERVER] * 3)
    run(gw.generate(req(cache=True), ctx()))
    res = run(gw.generate(req(cache=True), ctx()))
    assert not res.cache_hit and res.provider == "gemini"


# ---------- circuit breaker ----------

def test_breaker_opens_after_five_failures_then_half_opens_after_60s():
    gw, p, s = make(breaker=BreakerPolicy(failure_threshold=5, open_seconds=60))
    p.fail_next(*[K.SERVER] * 5)
    c = ctx()
    run(gw.generate(req(), c))  # 3 failures, failover
    run(gw.generate(req(), c))  # 2 more -> open, failover
    assert gw.breakers.is_open("gemini")
    before = len(p.calls)
    run(gw.generate(req(), c))
    assert len(p.calls) == before  # primary skipped while open
    gw.breakers.age_open_state("gemini", 61)
    res = run(gw.generate(req(), c))
    assert res.provider == "gemini" and not gw.breakers.is_open("gemini")


# ---------- modes ----------

def test_local_mode_uses_ollama_and_is_degraded():
    gw, *_ = make()
    c = ctx(mode=Mode.LOCAL)
    res = run(gw.generate(req(), c))
    assert res.provider == "ollama" and c.degraded and gw.recorder.records[0].degraded


def test_fake_mode_is_not_degraded():
    gw, *_ = make()
    c = ctx(mode=Mode.FAKE)
    assert run(gw.generate(req(), c)).provider == "fake" and not c.degraded


def test_replay_mode_never_calls_a_model():
    gw, p, s = make()
    with pytest.raises(ReplayModeError):
        run(gw.generate(req(), ctx(mode=Mode.REPLAY)))
    assert not p.calls and not s.calls and not gw.recorder.records


def test_embed_goes_through_the_same_failover_and_recording():
    gw, p, _ = make()
    p.fail_next(K.QUOTA)
    c = ctx()
    out = run(gw.embed(["a", "b"], c, step_key="embed:1"))
    assert len(out.vectors) == 2 and c.degraded
    assert [r.status for r in gw.recorder.records] == ["error", "ok"]


def test_from_env_builds_routes_and_never_guesses_models():
    cfg = from_env({"BEBSHAX_GEMINI_FAST_MODEL": "gm", "BEBSHAX_SECONDARY_FAST_MODEL": "x/sm",
                    "BEBSHAX_OLLAMA_FAST_MODEL": "om"})
    assert [r.provider for r in cfg.routes_for(Mode.LIVE, Tier.FAST)] == ["gemini", "secondary"]
    assert cfg.routes_for(Mode.LOCAL, Tier.FAST)[0].model == "om"
    with pytest.raises(LookupError):
        cfg.routes_for(Mode.LIVE, Tier.REASONING)

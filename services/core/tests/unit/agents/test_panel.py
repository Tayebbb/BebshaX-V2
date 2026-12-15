"""AI-06 acceptance: the persona panel. One fresh call per persona x scenario (S2), its own seed,
fidelity checks with one repair, invalid answers counted and never padded (E3, BR-6), selected cards
re-checked (BR-8), and per-provider concurrency limits in the gateway."""
from __future__ import annotations

import asyncio
import re
from collections import Counter

import pytest
from conftest import Harness, initial

from bebshax.agents.fake_llm import FakeLLM
from bebshax.agents.nodes.panel import call_seed, card_problems
from bebshax.agents.validation import fidelity_errors
from bebshax.llm import Gateway, GatewayConfig, Mode, Route, Tier
from bebshax.llm.config import from_env
from bebshax.llm.types import FailureKind, ProviderError, ProviderResult


def run(coro):
    return asyncio.run(coro)


def go(h: Harness, **kw):
    first = run(h.runner.start(initial(**kw)))
    assert first.status == "AWAITING_APPROVAL"
    return run(h.runner.approve())


def persona_requests(h: Harness, variant: str = "BASE"):
    fake = h.gateway.providers["fake"]
    return [r for _, r in fake.calls if r is not None and r.prompt_id.startswith("persona_respondent")
            and r.step_key.startswith(f"panel:{variant}:")]


# ---------------- independent sampling (S2) ----------------

def test_24_by_2_panel_completes_with_one_fresh_call_each():
    h = Harness()
    assert go(h).status == "PUBLISHED"
    h.assert_stream_valid()
    reqs = persona_requests(h)
    first_try = [r for r in reqs if len(r.messages) == 1]
    assert len(first_try) == 48
    assert len({r.step_key for r in first_try}) == 48
    ids = re.compile(r"per_F\d{3}")
    for r in reqs:  # fresh context: the request names exactly one persona and holds no one else's answers
        assert len(set(ids.findall(r.messages[0]["content"]))) == 1
        assert r.cache is False and r.temperature > 0


def test_each_call_has_its_own_reproducible_seed():
    h1, h2 = Harness(), Harness()
    go(h1)
    go(h2)
    s1 = sorted(h1.llm.persona_seeds)
    assert s1 == sorted(h2.llm.persona_seeds)
    base = {(p, s): seed for p, s, seed in s1}
    assert len(set(base.values())) == len(base) == 48
    assert call_seed(7, "per_F000", "scn_A", "BASE") != call_seed(7, "per_F000", "scn_A", "PARAPHRASE")
    assert call_seed(7, "per_F000", "scn_A", "BASE") != call_seed(8, "per_F000", "scn_A", "BASE")


# ---------------- answer rules, fidelity and repair ----------------

def test_out_of_role_answer_is_repaired_once_and_kept():
    h = Harness(llm=FakeLLM(out_of_role_persona="per_F003"))
    go(h)
    rows = [r for r in run(h.store.responses(h.run_id, "BASE")) if r["persona_id"] == "per_F003"]
    assert len(rows) == 2 and all(r["valid"] for r in rows)
    calls = [r for r in persona_requests(h) if ":per_F003:" in r.step_key]
    assert len(calls) == 4  # first try + one repair, per scenario
    assert "as the persona, not as an AI" in calls[1].messages[-1]["content"]


def test_schema_and_answer_rules_share_one_repair():
    h = Harness()
    provider = h.gateway.providers["fake"]
    original = provider.generate
    attempts = []
    key = "panel:BASE:per_F000:scn_A"

    async def mixed_failures(model, request):
        if request.step_key == key:
            attempts.append(request)
            if len(attempts) == 1:
                return ProviderResult('{"answers":[]}', 10, 10)
            if len(attempts) == 2:
                return ProviderResult('{"answers":[{"question_id":"q1","likert":3}]}', 10, 10)
        return await original(model, request)

    provider.generate = mixed_failures
    assert go(h).status == "PUBLISHED"
    row = next(r for r in run(h.store.responses(h.run_id, "BASE"))
               if (r["persona_id"], r["scenario_id"]) == ("per_F000", "scn_A"))
    assert len(attempts) == 2
    assert not row["valid"]


@pytest.mark.parametrize(("kind", "attempts"), [(FailureKind.SAFETY_BLOCK, 1), (FailureKind.TIMEOUT, 3)])
def test_panel_provider_failure_records_attempts_without_padding(kind, attempts):
    h = Harness()
    provider = h.gateway.providers["fake"]
    original = provider.generate
    key = "panel:BASE:per_F000:scn_A"

    async def fail_one(model, request):
        if request.step_key == key:
            raise ProviderError(kind, "synthetic provider fault")
        return await original(model, request)

    async def no_delay(_):
        return None

    provider.generate = fail_one
    h.gateway.sleep = no_delay
    assert go(h).status == "FAILED_PROVIDER"
    records = [r for r in h.gateway.recorder.records if r.step_key == key]
    assert len(records) == attempts
    assert all(r.status == "error" and r.failure_kind is kind for r in records)
    rows = run(h.store.responses(h.run_id, "BASE"))
    assert all((r["persona_id"], r["scenario_id"]) != ("per_F000", "scn_A") for r in rows)


def test_answer_contradicting_the_card_is_counted_invalid_not_replaced():
    h = Harness(llm=FakeLLM(wrong_age_persona="per_F005"))
    go(h)
    base = run(h.store.responses(h.run_id, "BASE"))
    assert len(base) == 48
    bad = [r for r in base if r["persona_id"] == "per_F005"]
    assert len(bad) == 2 and not any(r["valid"] for r in bad)
    assert sum(not r["valid"] for r in base) == 3  # plus per_F007's broken choice in scenario A
    last = [e for e in h.events if e["type"] == "panel.progress" and e["payload"]["variant"] == "BASE"][-1]
    assert last["payload"]["invalid"] == 3 and last["payload"]["completed"] == 48


def test_zero_valid_responses_ends_the_run_with_insufficient_data():
    h = Harness(llm=FakeLLM(all_invalid=True))
    out = go(h)
    assert out.status == "FAILED_INSUFFICIENT_DATA"
    h.assert_stream_valid()
    base = run(h.store.responses(h.run_id, "BASE"))
    assert len(base) == 48 and not any(r["valid"] for r in base)
    failed = [e for e in h.events if e["type"] == "node.failed"]
    assert [e["payload"]["node"] for e in failed] == ["panel_fanout"]
    assert failed[0]["payload"]["error_code"] == "INSUFFICIENT_DATA"
    assert "brief.published" not in h.types()
    assert not h.gate.published


@pytest.mark.parametrize("text,problems", [
    ("I am 34 years old and pay 150 taka.", 0),
    ("As a 54-year-old clerk I worry.", 1),
    ("aged 22, I like it", 1),
    ("I am 20 minutes away from the office.", 0),
    ("১৫ বছর ধরে চাকরি করছি", 0),
    ("আমি ৫৪ বছর বয়সী", 1),
    ("আমার বয়স ৩৪", 0),
    ("As an AI I have no preference.", 1),
    ("এআই হিসেবে বলছি", 1),
    ("It costs 80 taka at 1 pm.", 0),
])
def test_fidelity_check(text, problems):
    card = {"fields": {"age": {"value": 34, "provenance": "OBSERVED"}}}
    assert len(fidelity_errors([{"question_id": "q4", "text": text}], card)) == problems


# ---------------- selected cards are re-checked ----------------

def _with_selector_edit(h: Harness, edit):
    original = h.tools.select_personas

    async def select(args, scope):
        res = await original(args, scope)
        edit(res["personas"])
        return res

    h.tools.select_personas = select
    h.runner = h.new_runner()


def test_bad_cards_from_the_selector_never_reach_a_prompt():
    h = Harness()

    def edit(ps):
        ps[0]["card"]["fields"]["age"]["value"] = 15        # under 18 (BR-8)
        ps[1]["card"]["region_label"] = ""                  # no region label (BR-15)
        ps[2]["card"] = dict(ps[3]["card"])                 # duplicate persona

    _with_selector_edit(h, edit)
    assert go(h).status == "PUBLISHED"
    asked = {r.step_key.split(":")[2] for r in persona_requests(h)}
    assert asked.isdisjoint({"per_F000", "per_F001"}) and len(asked) == 21
    done = next(e for e in h.events if e["type"] == "node.completed" and e["payload"]["node"] == "select_panel")
    assert "3 card(s) rejected" in done["payload"]["summary"]
    assert card_problems({"region_label": "x", "fields": {"age": {"value": 40}}}) == []


def test_too_few_good_cards_means_the_panel_abstains():
    h = Harness()

    def edit(ps):
        for p in ps[:20]:
            p["card"]["fields"]["age"]["value"] = 12

    _with_selector_edit(h, edit)
    out = go(h)
    assert out.status == "PUBLISHED"  # evidence alone still makes a brief (BR-6 needs both empty)
    assert not persona_requests(h)
    assert "panel_fanout" not in {e["payload"].get("node") for e in h.events if e["type"] == "node.started"}


# ---------------- concurrency limits in the gateway ----------------

def test_gateway_caps_calls_in_flight_per_provider():
    llm = FakeLLM()
    provider = llm.provider()
    inner, live, peak = provider.generate, [0], [0]

    async def slow(model, req):
        live[0] += 1
        peak[0] = max(peak[0], live[0])
        try:
            await asyncio.sleep(0.002)
            return await inner(model, req)
        finally:
            live[0] -= 1

    provider.generate = slow
    cfg = GatewayConfig(max_concurrent={"fake": 3})
    for t in Tier:
        cfg.routes[(Mode.FAKE, t)] = [Route("fake", f"fake-{t.value}")]
    h = Harness(llm=llm, gateway=Gateway(config=cfg, providers={"fake": provider}))
    assert go(h).status == "PUBLISHED"
    assert 1 < peak[0] <= 3


def test_limits_are_read_from_the_environment():
    cfg = from_env({"BEBSHAX_GEMINI_MAX_CONCURRENT": "6", "BEBSHAX_GEMINI_RPM": "15"})
    assert cfg.max_concurrent == {"gemini": 6} and cfg.rpm == {"gemini": 15}
    with pytest.raises(ValueError):
        from_env({"BEBSHAX_OLLAMA_RPM": "0"})


def test_requests_per_minute_limit_is_applied():
    llm = FakeLLM()
    cfg = GatewayConfig(rpm={"fake": 2})
    for t in Tier:
        cfg.routes[(Mode.FAKE, t)] = [Route("fake", f"fake-{t.value}")]
    gw = Gateway(config=cfg, providers={"fake": llm.provider()})

    async def probe():
        async with gw._throttle("fake"):
            pass
        async with gw._throttle("fake"):
            pass
        third = asyncio.ensure_future(gw._throttle("fake").__aenter__())
        await asyncio.sleep(0.05)
        blocked = not third.done()
        third.cancel()
        return blocked

    assert run(probe())

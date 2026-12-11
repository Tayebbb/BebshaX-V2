"""AI-09 acceptance: the robustness sweep. Paraphrased, reordered and second-model variants of the panel
feed compute_robustness; verdicts are produced on the demo study; any variant not run says why, and a
sweep that cannot run at all emits robustness.skipped (09 AI-09, 05 S4)."""
from __future__ import annotations

import asyncio
from collections import Counter

import pytest
from langgraph.types import Command

from conftest import Harness, initial

from bebshax.agents.fake_llm import FakeLLM
from bebshax.agents.nodes._llm import read_inputs
from bebshax.llm import Gateway, GatewayConfig, Mode, Route, Tier

ALL3 = {"sensitivity": {"enabled": True, "variants": ["PARAPHRASE", "REORDER", "ALT_MODEL"]}}


def run(coro):
    return asyncio.run(coro)


def go(h, **kw):
    run(h.runner.start(initial(**kw)))
    return run(h.runner.approve())


def persona_calls(h, variant):
    return [(m, r) for m, r in h.gateway.providers["fake"].calls
            if r and r.prompt_id.startswith("persona") and r.step_key.startswith(f"panel:{variant}:")]


def completed(h, node):
    return next(e for e in h.events if e["type"] == "node.completed" and e["payload"]["node"] == node)["payload"]["summary"]


def test_all_three_variants_run_on_the_demo_study_and_give_verdicts():
    h = Harness(llm=FakeLLM(plan_overrides=ALL3), max_calls=600)
    assert go(h).status == "PUBLISHED"
    h.assert_stream_valid()
    for v in ("PARAPHRASE", "REORDER", "ALT_MODEL"):
        assert len(run(h.store.responses(h.run_id, v))) == 48, v
    ready = next(e for e in h.events if e["type"] == "robustness.ready")["payload"]
    assert sum(ready["verdict_counts"].values()) >= 1
    assert "checked: paraphrase, reorder, alt_model" in completed(h, "robustness")


def test_the_second_model_variant_really_uses_the_other_model_and_the_base_questions():
    h = Harness(llm=FakeLLM(plan_overrides=ALL3), max_calls=600)
    go(h)
    alt, base = persona_calls(h, "ALT_MODEL"), persona_calls(h, "BASE")
    assert alt and {m for m, _ in alt} == {"fake-reasoning"} and {m for m, _ in base} == {"fake-fast"}
    q_alt = read_inputs(alt[0][1])["questions"]
    q_base = read_inputs(next(r for _, r in base if ":" + alt[0][1].step_key.split(":", 2)[2] in r.step_key))["questions"]
    assert q_alt == q_base


def test_no_second_model_means_that_variant_is_dropped_with_a_reason():
    llm = FakeLLM(plan_overrides=ALL3)
    cfg = GatewayConfig()
    for t in Tier:  # both tiers on the same model: there is no "other" model to compare with
        cfg.routes[(Mode.FAKE, t)] = [Route("fake", "fake-one")]
    h = Harness(llm=llm, gateway=Gateway(config=cfg, providers={"fake": llm.provider()}), max_calls=600)
    assert go(h).status == "PUBLISHED"
    assert not run(h.store.responses(h.run_id, "ALT_MODEL"))
    assert "alt_model (no second model configured)" in completed(h, "robustness")


def test_a_tight_budget_runs_the_variants_that_fit():
    h = Harness(max_calls=110)  # room for one 48-call variant, not two
    assert go(h).status == "PUBLISHED"
    h.assert_stream_valid()
    assert len(run(h.store.responses(h.run_id, "PARAPHRASE"))) == 48
    assert not run(h.store.responses(h.run_id, "REORDER"))
    assert "robustness.skipped" not in h.types()
    assert "reorder (not enough budget)" in completed(h, "robustness")


def test_a_sweep_disabled_in_the_plan_says_so():
    h = Harness(llm=FakeLLM(plan_overrides={"sensitivity": {"enabled": False, "variants": []}}))
    assert go(h).status == "PUBLISHED"
    skip = next(e for e in h.events if e["type"] == "robustness.skipped")["payload"]
    assert skip["reason"] == "DISABLED_IN_PLAN"
    h.assert_stream_valid()


def test_a_finding_that_flips_under_another_variant_is_fragile_in_the_brief():
    h = Harness()  # the fake flips question q3 when options are reordered
    go(h)
    claims = run(h.store.claims(h.run_id))
    fragile = [c for c in claims if c["robustness"] == "FRAGILE"]
    assert fragile and all(c["type"] == "SYNTHETIC" for c in fragile)
    syn = run(h.store.get_step(h.run_id, "synthesizer"))["update"]
    assert {c["id"] for c in fragile} <= {v["claim_id"] for v in syn["draft"]["validation_plan"]}


def test_crash_during_the_sweep_resumes_without_repeating_calls():
    h = Harness()
    run(h.runner.start(initial()))
    fake = h.gateway.providers["fake"]
    real, seen = fake.generate, {"n": 0}

    async def crash_once(model, req):
        if req.step_key.startswith("panel:REORDER:") and seen["n"] < 20:
            seen["n"] += 1
            if seen["n"] == 20:
                raise KeyboardInterrupt  # the worker process dies mid-sweep
        return await real(model, req)

    fake.generate = crash_once
    with pytest.raises(KeyboardInterrupt):
        run(h.runner.app.ainvoke(Command(resume={"approved": True}), h.runner.config, context=h.runner.d,
                                 durability="sync"))
    fake.generate = real
    h.runner = h.new_runner()  # another worker picks the run up
    assert run(h.runner.resume()).status == "PUBLISHED"

    def paid(x):
        return Counter(r.step_key for r in x.gateway.recorder.records
                       if r.status == "ok" and not r.cache_hit and r.step_key.startswith("panel:REORDER:"))

    clean = Harness(run_id="run_CLEAN")
    go(clean)
    assert len(paid(h)) == 48
    assert paid(h) == Counter({k.replace("run_CLEAN", h.run_id): n for k, n in paid(clean).items()})  # no answer paid twice

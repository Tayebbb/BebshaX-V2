"""AI-11 acceptance: the bounded replan. At most one extra research round per run, started only for real
coverage gaps with at least one search not already run, only if the whole round fits the budget, and
decided inside the Critic's step so a resumed run decides the same way (09 AI-11: termination test,
replan event)."""
from __future__ import annotations

import asyncio

from conftest import Harness, initial

from bebshax.agents.fake_llm import FakeLLM
from bebshax.agents.nodes.critic import REPLAN_CALLS


def run(coro):
    return asyncio.run(coro)


def go(h, **kw):
    run(h.runner.start(initial(**kw)))
    return run(h.runner.approve())


def gap_reply(query):
    """A verifier that always reports one gap with the given query, on every pass."""
    def reply(inp):
        return {"claims": [{"claim_ref": c["ref"], "support": "SUPPORTED", "reason": "Fine."} for c in inp["claims"] if c["judge"]],
                "contradictions": [], "gaps": [{"hypothesis_id": inp["hypotheses"][-1]["id"], "missing": "Advance payments.",
                                                "suggested_query": query}]}
    return reply


def critic_summary(h, n=0):
    return [e for e in h.events if e["type"] == "node.completed" and e["payload"]["node"] == "critic"][n]["payload"]["summary"]


def test_a_gap_that_never_closes_still_gets_only_one_extra_round():
    h = Harness(llm=FakeLLM(critic_reply=gap_reply("advance payment refund fears Dhaka")))
    assert go(h).status == "PUBLISHED"
    h.assert_stream_valid()
    assert h.types().count("replan.started") == 1 and h.types().count("critic.summary") == 2
    assert "One extra research round" in critic_summary(h, 0)
    assert "already used" in critic_summary(h, 1)


def test_the_extra_round_searches_the_gap_query():
    h = Harness(llm=FakeLLM(critic_reply=gap_reply("advance payment refund fears Dhaka")))
    go(h)
    searched = [e["payload"]["args_summary"] for e in h.events
                if e["type"] == "tool.called" and e["node"] == "evidence_analyst"]
    assert "Query: advance payment refund fears Dhaka." in searched


def test_no_extra_round_when_the_gap_query_was_already_searched():
    h = Harness()
    run(h.runner.start(initial()))
    planned = run(h.runner.app.aget_state(h.runner.config)).values["plan"]["evidence_queries"][0]
    h.llm.critic_reply = gap_reply("  " + planned.upper() + "  ")  # same search, different case and spacing
    assert run(h.runner.approve()).status == "PUBLISHED"
    assert "replan.started" not in h.types()
    assert "every suggested search was already run" in critic_summary(h)


def test_no_extra_round_when_the_whole_round_does_not_fit_the_budget():
    probe = Harness(llm=FakeLLM(critic_reply=gap_reply("advance payment refund fears Dhaka")))
    go(probe)
    recs = probe.gateway.recorder.records
    used_before_critic = next(i for i, r in enumerate(recs) if r.step_key == "critic:0")
    h = Harness(llm=FakeLLM(critic_reply=gap_reply("advance payment refund fears Dhaka")),
                max_calls=used_before_critic + 1 + REPLAN_CALLS - 1)  # the critic call, plus one short of a round
    assert go(h).status == "PUBLISHED"  # the brief is still written
    assert "replan.started" not in h.types()
    assert "not enough budget" in critic_summary(h)


def test_no_gap_means_no_extra_round_and_no_note():
    h = Harness()
    go(h)
    assert "replan.started" not in h.types()
    assert "extra research round" not in critic_summary(h)


def test_the_decision_survives_a_resume():
    h = Harness(llm=FakeLLM(critic_reply=gap_reply("advance payment refund fears Dhaka")))
    go(h)
    first = [e["type"] for e in h.events]
    h.runner = h.new_runner()
    run(h.runner.resume())  # a finished run resumed again changes nothing
    assert [e["type"] for e in h.events] == first

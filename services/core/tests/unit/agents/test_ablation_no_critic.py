"""EV-03 "Full − Critic": with the eval-only switch the verifier checks nothing; without it, nothing changes."""
from __future__ import annotations

import asyncio
from dataclasses import replace

from conftest import Harness
from test_skeleton import initial


class NoCriticHarness(Harness):
    def new_runner(self):
        runner = super().new_runner()
        runner.d = replace(runner.d, ablation_no_critic=True)
        return runner


def _run(cls, run_id):
    h = cls(run_id=run_id)
    asyncio.run(h.runner.start(initial()))
    out = asyncio.run(h.runner.approve())
    state = asyncio.run(h.runner.app.aget_state(h.runner.config)).values
    critic_calls = [r for r in h.gateway.recorder.records if r.run_id == run_id and (r.prompt_id or "").startswith("critic")]
    return out, state, critic_calls


def test_switch_is_off_by_default_and_the_planted_fake_citation_is_caught():
    out, state, calls = _run(Harness, "run_AB0")
    assert out.status == "PUBLISHED" and calls
    assert any(v["support"] == "UNSUPPORTED" for v in state["critique"]["claims"].values())


def test_ablation_accepts_every_claim_unchecked_and_never_replans():
    out, state, calls = _run(NoCriticHarness, "run_AB1")
    verdicts = list(state["critique"]["claims"].values())
    assert out.status == "PUBLISHED" and verdicts and not calls
    assert all(v["support"] == "SUPPORTED" and v["check"] == "ABLATED" for v in verdicts)
    assert state.get("replans_used", 0) == 0

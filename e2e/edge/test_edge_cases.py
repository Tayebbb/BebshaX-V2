"""EV-04 golden edge suite (08 §4, E1–E10 + E14), automated at the level that exists today.

Agent/domain-level cases run now through the public ResearchRunner. Cases that need the HTTP API
(BE-02/BE-04, Pantha) or the persona pack build (ML-01, Pantha) are listed as skipped with the
dependency, so the suite shows exactly what is still uncovered rather than passing vacuously.
"""

from __future__ import annotations

import asyncio

import pytest

from bebshax.agents.fake_llm import FakeLLM
from bebshax.llm.types import FailureKind
from evals.harness.core import Faults, fake_gateway, load_golden, run_study

G4 = load_golden({"G4"})[0]
API = "needs the runs/studies HTTP API (BE-02/BE-04, Pantha); enable in e2e/api once it is on staging"


def go(study=G4, **kw):
    return asyncio.run(run_study(study, **kw))


def assert_no_brief(r):
    assert not any(e["type"] == "brief.published" for e in r.events)


@pytest.mark.skip(reason=f"E1 study without decision question -> 422 VALIDATION_FAILED: {API}")
def test_e1_title_only_study_is_rejected(): ...


def test_e2_all_sources_fail_and_panel_abstains():
    r = go(persona_count=0, corpus=[])
    assert r.status == "FAILED_INSUFFICIENT_DATA"
    assert r.failure["code"] == "INSUFFICIENT_DATA"
    assert_no_brief(r)


def test_e3_zero_valid_panel_responses_never_padded():
    r = go(gateway=fake_gateway(FakeLLM(all_invalid=True)), corpus=[])
    assert r.status == "FAILED_INSUFFICIENT_DATA"
    assert_no_brief(r)
    stored = asyncio.run(r.store.responses(r.run_id))
    assert stored and not any(x.get("valid") for x in stored), "invalid responses are stored and counted, not padded"


def test_e4_uncited_claims_never_published_as_evidence():
    r = go(gateway=fake_gateway(FakeLLM(uncited_claim=True)))
    assert r.status == "PUBLISHED"
    claims = asyncio.run(r.store.claims(r.run_id))
    ev = [c for c in claims if c["type"] == "EVIDENCE"]
    assert ev and all(c.get("citations") for c in ev), "every stored EVIDENCE claim has a citation"
    extracted = [e for e in r.events if e["type"] == "evidence.claims_extracted"]
    assert extracted and extracted[0]["payload"].get("dropped_uncited", 0) >= 1


@pytest.mark.skip(
    reason=f"E5 panel size 0/500 or duplicate options -> 422: {API} (plan rules are unit-tested in agents)"
)
def test_e5_invalid_plan_rejected_by_api(): ...


@pytest.mark.skip(reason=f"E6 client-sent id/run_id ignored: {API}")
def test_e6_client_ids_ignored(): ...


@pytest.mark.skip(reason=f"E7 HTML/script stripped from title/context: {API}")
def test_e7_html_stripped(): ...


def test_e8_no_claims_means_no_verification_and_no_brief():
    r = go(gateway=fake_gateway(FakeLLM(bad_citation=False, uncited_claim=False)), persona_count=0, corpus=[])
    assert r.status == "FAILED_INSUFFICIENT_DATA"
    assert not any(c.prompt_id.startswith("critic") for c in r.model_calls(None)), "no Critic model call"
    summary = [e["payload"] for e in r.events if e["type"] == "critic.summary"]
    # The deterministic citation pass still emits an all-zero summary; nothing is marked verified.
    assert all(s["supported"] == s["partial"] == 0 for s in summary)
    assert_no_brief(r)


def test_e9_claim_citing_missing_chunk_is_unsupported_and_withheld():
    r = go(gateway=fake_gateway(FakeLLM(bad_citation=True)))
    assert r.status == "PUBLISHED"
    claims = asyncio.run(r.store.claims(r.run_id))
    bad = [c for c in claims if c["support"] in ("UNSUPPORTED", "CONTRADICTED")]
    assert bad, "the claim with a non-existent chunk must not be SUPPORTED"
    pub = next(e for e in r.events if e["type"] == "brief.published")
    assert pub["payload"]["withheld_claims"] >= 1


def test_e10_invalid_json_twice_fails_llm_output():
    gw = fake_gateway()
    gw.providers["fake"].responses["planner"] = "not json"  # first answer and the one repair both invalid
    r = go(gateway=gw)
    assert r.status == "FAILED_LLM_OUTPUT"
    assert r.failure["code"] == "LLM_OUTPUT_INVALID"
    assert_no_brief(r)


def test_e10_invalid_json_once_is_repaired():
    gw = fake_gateway()
    gw.providers["fake"].fail_next("invalid")
    assert go(gateway=gw).status == "PUBLISHED"


@pytest.mark.skip(reason="E14 age-16 'senior executive director' card rejected at pack build: needs ML-01 (Pantha)")
def test_e14_impossible_persona_rejected_at_pack_build(): ...


def test_e18_all_429_mid_panel_fails_over_visibly():
    faults = Faults(fail=FailureKind.RATE_LIMIT, match="persona_respondent", after=5)
    r = go(gateway=fake_gateway(faults=faults, secondary=True))
    assert r.status == "PUBLISHED" and r.degraded
    deg = [e for e in r.events if e["type"] == "model.degraded"]
    assert deg and deg[0]["payload"]["reason"] == "RATE_LIMIT", "failover must be visible, never silent"


def test_e18_failover_disabled_ends_failed_provider():
    faults = Faults(fail=FailureKind.RATE_LIMIT, match="persona_respondent", after=5)
    r = go(gateway=fake_gateway(faults=faults, secondary=True), allow_failover=False)
    assert r.status == "FAILED_PROVIDER"
    assert not r.degraded
    assert_no_brief(r)

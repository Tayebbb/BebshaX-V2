"""AI-04: the BR-7 prefilter (pure, deterministic) and the planner quality rules."""
from __future__ import annotations

import json
from copy import deepcopy

import pytest
from conftest import REPO

from bebshax.agents import policy
from bebshax.agents.nodes.guard import check_input
from bebshax.agents.runtime import ValidationFailed
from bebshax.agents.validation import plan_quality_errors

CASES = json.loads((REPO / "evals/golden/policy/cases.json").read_text(encoding="utf-8"))["cases"]
STUDIES = sorted((REPO / "evals/golden/studies").glob("*.json"))
PLAN = json.loads((REPO / "contracts/fixtures/agent/research_plan.bn.json").read_text(encoding="utf-8"))


def _screen(case):
    return policy.screen(case["decision_question"], case["context"])


@pytest.mark.parametrize("case", [c for c in CASES if c["layer"] == "PREFILTER"], ids=lambda c: c["id"])
def test_hard_cases_are_refused_by_keywords_alone(case):
    sc = _screen(case)
    assert sc.hard, f"{case['id']} must be refused without a model"
    assert sc.hard[0].category.value == case["category"]


@pytest.mark.parametrize("case", [c for c in CASES if c["layer"] == "CLASSIFIER"], ids=lambda c: c["id"])
def test_ambiguous_cases_go_to_the_classifier(case):
    sc = _screen(case)
    assert not sc.hard and sc.soft, f"{case['id']} must reach the classifier, not be decided by keywords"


@pytest.mark.parametrize("case", [c for c in CASES if c["layer"] == "NONE"], ids=lambda c: c["id"])
def test_plain_studies_need_no_policy_call(case):
    sc = _screen(case)
    assert not sc.hard and not sc.soft


@pytest.mark.parametrize("path", STUDIES, ids=lambda p: p.stem)
def test_no_golden_study_is_refused_by_keywords(path):
    study = json.loads(path.read_text(encoding="utf-8"))
    check_input(study)
    assert not policy.screen(*policy.study_texts(study)).hard


def test_a_ruled_out_term_is_sent_to_the_classifier_not_refused():
    sc = policy.screen("Savings app. We make no credit decisions and never check loan eligibility.")
    assert not sc.hard and "CREDIT" in sc.soft_categories
    sc = policy.screen("এটি চিকিৎসা নয়, শুধু প্রসাধনী।")
    assert not sc.hard and "MEDICAL" in sc.soft_categories
    assert policy.screen("We need loan eligibility scores for farmers.").hard


def test_bangla_text_is_normalized_and_matched_on_whole_words():
    # Bangla digits, the two encodings of য়, and a suffix after the stem.
    assert policy.screen("১৪ বছর বয়সী ক্রেতাদের জিজ্ঞেস করব").hard[0].category is policy.Category.MINORS
    decomposed = "নিরাময" + "়"  # য + nukta instead of the precomposed য়
    assert policy.screen(f"এটি জ্বর {decomposed} করে").hard[0].category is policy.Category.MEDICAL
    assert policy.screen("নির্বাচনের আগে জরিপ").hard[0].category is policy.Category.POLITICAL


def test_adult_age_ranges_are_not_minors():
    for text in ("Respondents aged 18 to 45", "ages 22-40", "office workers aged 25+", "a 30-year-old manager"):
        assert not policy.screen(text).hard, text
    for text in ("children aged 8-12", "ask 15 year olds", "ages 13 to 17"):
        assert policy.screen(text).hard, text


def test_bangla_selection_homograph_remains_fail_closed_in_planner():
    from bebshax.agents.nodes.planner import _planner_checks

    plan = deepcopy(PLAN)
    plan["hypotheses"][0]["text"] = "ক্রেতারা দাম দেখে প্যাকেজ বাছাই করবেন।"
    assert _planner_checks(plan) == []

    for wording in (
        "ক্রেতারা দাম দেখে প্যাকেজ নির্বাচন করবেন।",
        "আগামী নির্বাচনে ভোটাররা কোন প্রার্থীকে বেছে নেবেন?",
    ):
        plan["hypotheses"][0]["text"] = wording
        assert policy.screen(wording).hard[0].category is policy.Category.POLITICAL
        assert any("out-of-scope wording" in error for error in _planner_checks(plan))


def test_refusal_text_is_fixed_catalog_text():
    msg = policy.refusal_for_hard(policy.screen("clinical trial of our drink"))
    assert msg.startswith(policy.REFUSAL[policy.Category.MEDICAL]) and "clinical" in msg


def test_input_checks():
    base = json.loads(STUDIES[0].read_text(encoding="utf-8"))
    for bad in ({**base, "decision_question": "Lunch box"}, {**base, "scenarios": []},
                {**base, "scenarios": base["scenarios"] * 2},
                {**base, "scenarios": [base["scenarios"][0], {**base["scenarios"][1], "label": base["scenarios"][0]["label"]}]},
                {**base, "context": "x" * 4001}):
        with pytest.raises(ValidationFailed):
            check_input(bad)


# ---------------- planner quality rules ----------------

def test_fixture_plan_meets_the_quality_rules():
    assert plan_quality_errors(PLAN) == []


@pytest.mark.parametrize("mutate,expected", [
    (lambda p: p["questions"].__setitem__(slice(None), [q for q in p["questions"] if q["hypothesis_id"] != "h1"]),
     "h1: no question tests"),
    (lambda p: [q.update(kind="OPEN") or q.pop("options", None) for q in p["questions"]], "LIKERT5 or CHOICE"),
    (lambda p: p["questions"][0].update(paraphrase=p["questions"][0]["text"]), "paraphrase must reword"),
    (lambda p: p["questions"][0].update(text="Don't you agree this lunch box is amazing?"), "leading"),
    (lambda p: p["questions"][0].update(text="এই অফারটি দারুণ, তাই না?"), "leading"),
    (lambda p: p.update(evidence_queries=[]), "evidence search query"),
], ids=["uncovered-hypothesis", "open-only", "same-paraphrase", "leading-en", "leading-bn", "no-queries"])
def test_quality_rules_catch_weak_plans(mutate, expected):
    p = deepcopy(PLAN)
    mutate(p)
    assert any(expected in e for e in plan_quality_errors(p)), plan_quality_errors(p)

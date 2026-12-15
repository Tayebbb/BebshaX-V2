"""AX-BE-06 acceptance: planted duplicates/conflicts are flagged, normal fixtures are unchanged and unflagged."""
from __future__ import annotations

import copy

from bebshax.ml.quality import NOTE, quality_flags

QUESTIONS = [{"id": "q1", "kind": "LIKERT5"}, {"id": "q2", "kind": "CHOICE", "options": ["A", "B", "C"]},
             {"id": "q3", "kind": "OPEN"}]
FACETS = {"age_min": 22, "age_max": 45, "first_language": "bn"}
OPEN = ["price matters most to me", "I want reliable delivery every day", "hygiene is my main worry",
        "I would try it once first", "my office colleagues decide", "discounts make me switch",
        "I cook at home mostly", "taste beats price for me", "I order only on weekends", "packaging must be clean"]


def resp(i, scn="scn_A", variant="BASE", valid=True, likert=None, choice=None, text=None):
    answers = [{"question_id": "q1", "likert": likert or (i % 5) + 1},
               {"question_id": "q2", "choice": choice or "ABC"[i % 3]},
               {"question_id": "q3", "text": text or OPEN[i % len(OPEN)]}] if valid else []
    return {"persona_id": f"per_{i:02d}", "scenario_id": scn, "variant": variant, "valid": valid, "answers": answers}


def card(i, age=30, lang="bn"):
    return {"persona_id": f"per_{i:02d}", "fields": {"age": {"value": age}, "first_language": {"value": lang}}}


def clean():
    return [resp(i) for i in range(10)], [card(i, age=22 + i) for i in range(10)]


def codes(flags):
    return [f["code"] for f in flags]


def test_normal_panel_is_not_flagged_and_not_modified():
    responses, cards = clean()
    before = copy.deepcopy((responses, cards))
    assert quality_flags(responses, questions=QUESTIONS, cards=cards, facets=FACETS) == []
    assert (responses, cards) == before


def test_planted_duplicates_and_near_duplicates_are_flagged():
    responses, cards = clean()
    responses[3] = {**resp(1), "persona_id": "per_03"}                         # exact copy of per_01
    responses[5] = resp(5, text="Every day, I want reliable delivery!")   # same words, reordered
    responses[5]["answers"][0]["likert"], responses[5]["answers"][1]["choice"] = 2, "B"
    [dup] = [f for f in quality_flags(responses, questions=QUESTIONS) if f["code"] == "DUPLICATE_RESPONSES"]
    assert "per_01~per_03@scn_A:BASE" in dup["refs"] and "per_01~per_05@scn_A:BASE" in dup["refs"]
    assert dup["note"] == NOTE and dup["severity"] == "WARN"


def test_same_answers_in_different_scenarios_are_not_duplicates():
    responses = [resp(1), {**resp(1, scn="scn_B"), "persona_id": "per_02"}]
    assert "DUPLICATE_RESPONSES" not in codes(quality_flags(responses))


def test_invalid_rate_attribute_conflicts_and_homogeneity():
    responses, cards = clean()
    responses += [resp(20 + i, valid=False) for i in range(4)]                  # 4/14 ≈ 29% invalid
    cards[2] = card(2, age=61)
    cards[4] = card(4, lang="hi")
    flags = quality_flags(responses, questions=QUESTIONS, cards=cards, facets=FACETS)
    by = {f["code"]: f for f in flags}
    assert by["INVALID_RATE"]["rate"] == round(4 / 14, 4)
    assert by["ATTRIBUTE_CONFLICT"]["refs"] == ["per_02:age=61", "per_04:first_language=hi"]
    same = [resp(i, likert=3, choice="A") for i in range(10)]
    [h] = quality_flags(same, questions=QUESTIONS)[-1:]
    assert h["code"] == "HOMOGENEITY" and h["refs"] == ["q1@scn_A=3 (10/10)", "q2@scn_A=A (10/10)"]


def test_flags_are_deterministic_regardless_of_input_order():
    responses, cards = clean()
    responses[3] = {**resp(1), "persona_id": "per_03"}
    a = quality_flags(responses, questions=QUESTIONS, cards=cards, facets=FACETS)
    b = quality_flags(list(reversed(responses)), questions=QUESTIONS, cards=list(reversed(cards)), facets=FACETS)
    assert a == b


def test_flags_match_the_contract_and_run_on_a_real_fake_workflow_panel():
    import asyncio
    import json
    import sys
    from pathlib import Path

    from jsonschema import Draft202012Validator

    root = Path(__file__).resolve().parents[5]
    tools = json.loads((root / "contracts/agent/tools.schema.json").read_text(encoding="utf-8"))
    v = Draft202012Validator({**tools["$defs"]["quality_flag"], "$defs": tools["$defs"]})
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "agents"))
    from test_real_stats import RealStatsHarness
    from test_skeleton import initial

    h = RealStatsHarness(run_id="run_QF1")
    asyncio.run(h.runner.start(initial()))
    asyncio.run(h.runner.approve())
    state = asyncio.run(h.runner.app.aget_state(h.runner.config)).values
    responses = asyncio.run(h.store.responses("run_QF1"))
    flags = quality_flags(responses, questions=state["plan"]["questions"])
    assert responses and all(not list(v.iter_errors(f)) for f in flags)
    planted = quality_flags([{**r, "valid": False} for r in responses])
    assert [f["code"] for f in planted] == ["INVALID_RATE"] and not list(v.iter_errors(planted[0]))

"""ML-04 statistics: determinism (NFR-4), interval properties, paired deltas, diversity, contract shape."""
from __future__ import annotations

import asyncio
import json
import random

from bebshax.agents.ports import MemoryStore
from bebshax.ml.stats import Options, compute
from bebshax.ml.tools import PanelStatsTools
from bebshax.tools.fakes import FakeTools
from bebshax.tools.registry import Scope

SCOPE = Scope(workspace_id="ws_1", run_id="run_1")


def rows_for(answers: dict[str, dict[str, list]], variant="BASE", invalid=0) -> list[dict]:
    """answers: scenario → question → per-persona values (persona i answers index i)."""
    rows = []
    for s, qs in answers.items():
        n = max(len(v) for v in qs.values())
        for i in range(n):
            ans = [{"question_id": q, ("likert" if isinstance(v[i], int) else "choice"): v[i]}
                   for q, v in qs.items() if i < len(v)]
            rows.append({"persona_id": f"per_{i:03d}", "scenario_id": s, "variant": variant, "valid": True, "answers": ans})
        for j in range(invalid):
            rows.append({"persona_id": f"per_X{j}", "scenario_id": s, "variant": variant, "valid": False, "answers": []})
    return rows


def by_id(out):
    return {s["stat_id"]: s for s in out["stats"]}


def random_rows(rng: random.Random) -> list[dict]:
    n = rng.randint(2, 30)
    return rows_for({s: {"q1": [rng.randint(1, 5) for _ in range(n)],
                         "q2": [rng.choice(["Daily", "Weekly", "Never"]) for _ in range(n)]}
                     for s in ("scn_A", "scn_B")}, invalid=rng.randint(0, 3))


def test_same_inputs_and_seed_give_byte_identical_json_whatever_the_row_order():
    gen = random.Random(7)
    for _ in range(25):
        rows = random_rows(gen)
        a = json.dumps(compute(rows, Options(seed=42, bootstrap_b=300)), sort_keys=True)
        shuffled = rows[:]
        gen.shuffle(shuffled)
        assert json.dumps(compute(shuffled, Options(seed=42, bootstrap_b=300)), sort_keys=True) == a


def test_intervals_contain_the_point_estimate_and_counts_add_up():
    gen = random.Random(11)
    for _ in range(40):
        rows = random_rows(gen)
        out = compute(rows, Options(seed=gen.randint(0, 10**6), bootstrap_b=200))
        assert out["n_valid"] + out["n_invalid"] == len(rows)
        for s in out["stats"]:
            v = s["value"]
            if s["kind"] in ("CI", "DELTA"):
                assert v["lo"] <= v["mean"] <= v["hi"] and v["level"] == 0.95
            if s["kind"] == "DIST":
                assert sum(v["counts"].values()) == s["n"]
            if s["kind"] == "DIVERSITY":
                assert 0.0 <= v["entropy_norm"] <= 1.0


def test_seed_changes_the_interval_not_the_mean():
    rows = rows_for({"scn_A": {"q1": [1, 2, 3, 4, 5, 2, 3, 4]}})
    cis = [by_id(compute(rows, Options(seed=k, bootstrap_b=200)))["st_q1S1B"]["value"] for k in range(6)]
    assert {c["mean"] for c in cis} == {3.0}
    assert len({(c["lo"], c["hi"]) for c in cis}) > 1


def test_paired_delta_uses_only_personas_who_answered_both_scenarios():
    rows = rows_for({"scn_A": {"q1": [2, 2, 3, 3, 1]}, "scn_B": {"q1": [3, 3, 4, 4]}})   # per_004 has no scn_B
    d = by_id(compute(rows, Options(seed=3)))["st_q1DB"]
    assert d["n"] == 4 and d["scenario_id"] is None
    assert d["value"] | {} == {"a": "scn_A", "b": "scn_B", "mean": 1.0, "lo": 1.0, "hi": 1.0, "level": 0.95}


def test_identical_answers_are_flagged_as_low_diversity_and_a_spread_is_not():
    rows = rows_for({"scn_A": {"q1": [4] * 10, "q2": ["Weekly"] * 10, "q3": [1, 2, 3, 4, 5] * 2}})
    s = by_id(compute(rows, Options(seed=1)))
    assert s["st_q1S1BE"]["value"] == {"entropy_norm": 0.0, "warn": True}
    assert s["st_q2S1BE"]["value"] == {"entropy_norm": 0.0, "warn": True}
    assert s["st_q3S1BE"]["value"] == {"entropy_norm": 1.0, "warn": False}
    assert s["st_q1S1B"]["value"]["lo"] == s["st_q1S1B"]["value"]["hi"] == 4.0


def test_choice_questions_get_counts_but_no_mean_or_delta():
    rows = rows_for({"scn_A": {"q2": ["Daily", "Weekly", "Weekly"]}, "scn_B": {"q2": ["Never", "Weekly", "Weekly"]}})
    kinds = {s["kind"] for s in compute(rows, Options(seed=1))["stats"]}
    assert kinds == {"DIST", "DIVERSITY"}
    assert by_id(compute(rows, Options(seed=1)))["st_q2S1BH"]["value"] == {"counts": {"Daily": 1, "Weekly": 2}}


def test_variant_and_question_filters():
    rows = rows_for({"scn_A": {"q1": [1, 2], "q2": [3, 4]}}) + rows_for({"scn_A": {"q1": [5, 5]}}, variant="REORDER")
    out = compute(rows, Options(seed=1, variant="REORDER", question_ids=frozenset({"q1"})))
    assert {s["stat_id"] for s in out["stats"]} == {"st_q1S1RH", "st_q1S1R", "st_q1S1RE"}
    assert out["n_valid"] == 2


def test_tool_output_validates_against_the_contract_and_is_stored():
    data = MemoryStore()
    reg = FakeTools(data).registry()
    reg.impls.update(PanelStatsTools(data).impls())
    rows = rows_for({"scn_A": {"q1": [1, 2, 4, 5], "q2": ["Daily", "Weekly", "Daily", "Never"]},
                     "scn_B": {"q1": [3, 3, 5, 5], "q2": ["Weekly"] * 4}}, invalid=1)

    async def go():
        for r in rows:
            await data.save_response(SCOPE.run_id, r)
        out = await reg.call("compute_stats", {"seed": 9, "variant": "BASE", "bootstrap_b": 500}, SCOPE, node="stats")
        return out, await data.stats(SCOPE.run_id)
    out, stored = asyncio.run(go())
    assert out["n_invalid"] == 2 and len(stored) == len(out["stats"]) > 0

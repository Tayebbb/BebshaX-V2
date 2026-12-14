"""ML-05 robustness verdicts on planted cases (08 §3: large real difference → STABLE; order-sensitive → FRAGILE)."""
from __future__ import annotations

import random

from bebshax.ml.robustness import verdicts
from bebshax.ml.stats import Options, compute


def panel(variant: str, shift: float, rng: random.Random, n: int = 24) -> list[dict]:
    rows = []
    for i in range(n):
        a = rng.randint(1, 3)
        b = max(1, min(5, round(a + shift + rng.choice([-0.4, 0, 0.4]))))
        for s, v in (("scn_A", a), ("scn_B", b)):
            rows.append({"persona_id": f"per_{i:03d}", "scenario_id": s, "variant": variant, "valid": True,
                         "answers": [{"question_id": "q1", "likert": v}]})
    return rows


def run_case(shifts: dict[str, float], seed: int) -> dict:
    rng = random.Random(seed)
    stats = []
    for variant, shift in shifts.items():
        stats += compute(panel(variant, shift, rng), Options(seed=seed, variant=variant, bootstrap_b=500))["stats"]
    [v] = verdicts(stats, [x for x in shifts if x != "BASE"])
    return v


def test_planted_cases_meet_the_8_of_10_gate():
    expected = []
    for seed in range(5):   # a large real difference that survives paraphrase, reorder and another model
        expected.append(run_case({"BASE": 2, "PARAPHRASE": 2, "REORDER": 1.5, "ALT_MODEL": 2}, seed)["verdict"] == "STABLE")
    for seed in range(5, 10):   # option-order-sensitive wording: reversing the options reverses the preference
        v = run_case({"BASE": 1.5, "PARAPHRASE": 1, "REORDER": -1.5}, seed)
        expected.append(v["verdict"] in ("FRAGILE", "INCONCLUSIVE") and v["flipped_in"] in ([], ["REORDER"]))
    assert sum(expected) >= 8, expected
    assert all(expected)   # the planted data are clear-cut, so every case should land


def test_no_variants_or_a_zero_base_delta_is_never_stable():
    rng = random.Random(1)
    stats = compute(panel("BASE", 2, rng), Options(seed=1))["stats"]
    assert verdicts(stats, ["PARAPHRASE"])[0]["verdict"] == "INCONCLUSIVE"   # nothing was checked
    flat = [{**s, "value": {**s["value"], "mean": 0.0, "lo": -0.1, "hi": 0.1}} if s["kind"] == "DELTA" else s for s in stats]
    assert verdicts(flat, [])[0]["verdict"] == "INCONCLUSIVE"


def test_verdict_shape_and_order_are_deterministic():
    a = run_case({"BASE": 2, "REORDER": 2}, 3)
    assert a == run_case({"BASE": 2, "REORDER": 2}, 3)
    assert a["base_delta_stat_id"] == "st_q1DB" and a["variants_checked"] == ["REORDER"]

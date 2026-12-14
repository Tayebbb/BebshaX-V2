"""Robustness verdicts (ML-05, 05 §S4, FR-14).

For each base scenario delta:
- FRAGILE if the delta's sign flips in any checked variant (a variant delta of exactly 0 counts as a flip);
- STABLE if no variant flips, at least one variant was checked, and the base CI excludes 0;
- INCONCLUSIVE otherwise (including a base delta of exactly 0, or no variant to check).
Deterministic: verdicts are sorted by stat id and depend only on the stored stats.
"""
from __future__ import annotations


def _sign(x: float) -> int:
    return (x > 0) - (x < 0)


def _key(stat_id: str, variant_code: str) -> str:
    """Base delta id → the same delta's id in another variant (st_q3DB → st_q3DP)."""
    return stat_id[:-1] + variant_code


def verdicts(stats: list[dict], variants: list[str]) -> list[dict]:
    from .stats import VARIANT_CODE
    deltas = {s["stat_id"]: s for s in stats if s["kind"] == "DELTA"}
    out = []
    for sid, base in sorted(deltas.items()):
        if base["variant"] != "BASE":
            continue
        sign = _sign(base["value"]["mean"])
        checked = [v for v in variants if _key(sid, VARIANT_CODE[v]) in deltas]
        flipped = [v for v in checked if sign and _sign(deltas[_key(sid, VARIANT_CODE[v])]["value"]["mean"]) != sign]
        excludes_zero = base["value"]["lo"] > 0 or base["value"]["hi"] < 0
        if flipped:
            verdict = "FRAGILE"
        elif sign and checked and excludes_zero:
            verdict = "STABLE"
        else:
            verdict = "INCONCLUSIVE"
        out.append({"question_id": base["question_id"], "verdict": verdict, "base_delta_stat_id": sid,
                    "variants_checked": checked, "flipped_in": flipped})
    return out

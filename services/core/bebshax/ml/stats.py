"""Deterministic panel statistics (ML-04, 05 §S3/S5, FR-07, NFR-4).

Pure functions over stored panel responses. The same rows, seed and options give byte-identical output:
every bootstrap draws from its own `random.Random` seeded by sha256(seed, stat_id), and answers are
ordered by persona id, so stats depend neither on computation order nor on the order rows come back from the store; and all floats are rounded before they leave this module.

- DIST: answer counts per scenario (Likert 1–5 and choice items).
- CI: Likert mean with a percentile bootstrap interval (B resamples, default 2,000).
- DELTA: Likert scenario difference (each scenario against the first) from a paired bootstrap over the
  personas who answered both. Unpaired personas are left out, not imputed.
- DIVERSITY: normalised entropy of the answer distribution, with a warning below `warn_below`
  (provisional 0.5 until EV-02 calibrates it; 05 §S5).
Open-text answers produce no statistic (05 §S3: counts and quotes only, handled by the synthesizer).
"""
from __future__ import annotations

import hashlib
import math
import random
from collections import Counter
from dataclasses import dataclass

LEVEL = 0.95
LIKERT_SCALE = 5
DIVERSITY_WARN_BELOW = 0.5   # provisional; EV-02 threshold calibration replaces it
VARIANT_CODE = {"BASE": "B", "PARAPHRASE": "P", "REORDER": "R", "ALT_MODEL": "A"}


@dataclass(frozen=True)
class Options:
    seed: int
    variant: str = "BASE"
    bootstrap_b: int = 2000
    question_ids: frozenset[str] | None = None
    warn_below: float = DIVERSITY_WARN_BELOW


def _r(x: float) -> float:
    return round(x + 0.0, 4)   # +0.0 turns -0.0 into 0.0 so JSON stays byte-identical


def _rng(seed: int, stat_id: str) -> random.Random:
    digest = hashlib.sha256(f"{seed}:{stat_id}".encode()).digest()
    return random.Random(int.from_bytes(digest[:8], "big"))


def _percentile(sorted_xs: list[float], p: float) -> float:
    """Linear-interpolated percentile of a sorted list (same as numpy's default)."""
    k = (len(sorted_xs) - 1) * p
    lo, hi = math.floor(k), math.ceil(k)
    return sorted_xs[lo] + (sorted_xs[hi] - sorted_xs[lo]) * (k - lo)


def bootstrap_mean_ci(xs: list[float], b: int, rng: random.Random) -> tuple[float, float, float]:
    n = len(xs)
    mean = sum(xs) / n
    if n == 1:
        return mean, mean, mean
    means = sorted(sum(xs[rng.randrange(n)] for _ in range(n)) / n for _ in range(b))
    alpha = (1 - LEVEL) / 2
    return mean, _percentile(means, alpha), _percentile(means, 1 - alpha)


def normalised_entropy(counts: dict[str, int], k: int) -> float:
    total = sum(counts.values())
    if total == 0 or k <= 1:
        return 0.0
    h = -sum((c / total) * math.log(c / total) for c in counts.values() if c)
    return h / math.log(k)


def _answers(rows: list[dict], opts: Options) -> dict[str, dict[str, dict[str, object]]]:
    """question_id → scenario_id → persona_id → answer value (likert int or choice str)."""
    out: dict[str, dict[str, dict[str, object]]] = {}
    for r in rows:
        for a in r["answers"]:
            q = a["question_id"]
            if opts.question_ids is not None and q not in opts.question_ids:
                continue
            value = a.get("likert", a.get("choice"))
            if value is None:
                continue
            out.setdefault(q, {}).setdefault(r["scenario_id"], {})[r["persona_id"]] = value
    return out


def compute(rows: list[dict], opts: Options) -> dict:
    """rows: stored panel responses of the run (any variant). Returns compute_stats_out."""
    v = VARIANT_CODE[opts.variant]
    mine = [r for r in rows if r.get("variant", "BASE") == opts.variant]
    valid = [r for r in mine if r["valid"]]
    scenarios = sorted({r["scenario_id"] for r in mine})
    idx = {s: i for i, s in enumerate(scenarios, start=1)}
    stats: list[dict] = []
    for q, by_scn in sorted(_answers(valid, opts).items(), key=lambda kv: int(kv[0][1:])):
        likert = all(isinstance(x, int) for per in by_scn.values() for x in per.values())
        for s in sorted(by_scn, key=idx.get):
            per = by_scn[s]
            base = f"st_{q}S{idx[s]}{v}"
            counts = Counter(str(x) for x in per.values())
            stats.append(_stat(f"{base}H", q, s, opts, "DIST", len(per), {"counts": dict(sorted(counts.items()))}))
            if likert:
                m, lo, hi = bootstrap_mean_ci([float(per[p]) for p in sorted(per)], opts.bootstrap_b, _rng(opts.seed, base))
                stats.append(_stat(base, q, s, opts, "CI", len(per),
                                   {"mean": _r(m), "lo": _r(lo), "hi": _r(hi), "level": LEVEL}))
            k = LIKERT_SCALE if likert else len(counts)
            ent = normalised_entropy(counts, k)
            stats.append(_stat(f"{base}E", q, s, opts, "DIVERSITY", len(per),
                               {"entropy_norm": _r(ent), "warn": ent < opts.warn_below}))
        if likert:
            stats.extend(_deltas(q, by_scn, scenarios, idx, opts))
    return {"seed": opts.seed, "n_valid": len(valid), "n_invalid": len(mine) - len(valid), "stats": stats}


def _deltas(q, by_scn, scenarios, idx, opts: Options) -> list[dict]:
    present = [s for s in scenarios if s in by_scn]
    if len(present) < 2:
        return []
    a, out = present[0], []
    for b in present[1:]:
        pairs = sorted(set(by_scn[a]) & set(by_scn[b]))
        if len(pairs) < 2:
            continue
        diffs = [float(by_scn[b][p]) - float(by_scn[a][p]) for p in pairs]
        sid = f"st_{q}D{VARIANT_CODE[opts.variant]}" if idx[b] == 2 else f"st_{q}D{idx[b]}{VARIANT_CODE[opts.variant]}"
        m, lo, hi = bootstrap_mean_ci(diffs, opts.bootstrap_b, _rng(opts.seed, sid))
        out.append(_stat(sid, q, None, opts, "DELTA", len(pairs),
                         {"a": a, "b": b, "mean": _r(m), "lo": _r(lo), "hi": _r(hi), "level": LEVEL}))
    return out


def _stat(stat_id, q, s, opts: Options, kind, n, value) -> dict:
    return {"stat_id": stat_id, "question_id": q, "scenario_id": s, "variant": opts.variant,
            "kind": kind, "n": n, "value": value}

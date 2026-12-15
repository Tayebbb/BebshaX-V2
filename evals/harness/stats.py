"""Bootstrap confidence intervals (08 §1.3): every metric over a sample reports N and a 95% CI."""

from __future__ import annotations

import random
import statistics
from collections.abc import Callable, Sequence
from dataclasses import dataclass


@dataclass(frozen=True)
class Estimate:
    n: int
    point: float
    lo: float
    hi: float

    def fmt(self, pct: bool = False, digits: int = 2) -> str:
        if self.n == 0:
            return "n/a (N=0)"
        f = (lambda v: f"{v * 100:.{max(digits - 2, 0)}f}%") if pct else (lambda v: f"{v:.{digits}f}")
        return f"{f(self.point)} [95% CI {f(self.lo)}–{f(self.hi)}] (N={self.n})"


def _quantile(sorted_vals: Sequence[float], q: float) -> float:
    if not sorted_vals:
        raise ValueError("empty sample")
    pos = q * (len(sorted_vals) - 1)
    lo = int(pos)
    hi = min(lo + 1, len(sorted_vals) - 1)
    return sorted_vals[lo] + (sorted_vals[hi] - sorted_vals[lo]) * (pos - lo)


def percentile(values: Sequence[float], q: float) -> float:
    """Linear-interpolated percentile, q in [0, 100]."""
    return _quantile(sorted(values), q / 100)


def bootstrap_ci(
    values: Sequence[float],
    stat: Callable[[Sequence[float]], float] = statistics.fmean,
    *,
    n_boot: int = 2000,
    alpha: float = 0.05,
    seed: int = 42,
) -> Estimate:
    """Percentile bootstrap. Deterministic for a given seed."""
    vals = list(values)
    if not vals:
        return Estimate(0, float("nan"), float("nan"), float("nan"))
    rng = random.Random(seed)
    k = len(vals)
    boots = sorted(stat([vals[rng.randrange(k)] for _ in range(k)]) for _ in range(n_boot))
    return Estimate(k, stat(vals), _quantile(boots, alpha / 2), _quantile(boots, 1 - alpha / 2))


def paired_bootstrap_diff(
    a: Sequence[float],
    b: Sequence[float],
    *,
    n_boot: int = 2000,
    alpha: float = 0.05,
    seed: int = 42,
) -> Estimate:
    """CI of mean(a - b) over paired items (08 §1.3: comparisons use paired bootstrap)."""
    if len(a) != len(b):
        raise ValueError("paired samples must have the same length")
    return bootstrap_ci([x - y for x, y in zip(a, b, strict=True)], n_boot=n_boot, alpha=alpha, seed=seed)

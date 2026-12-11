"""Per-provider circuit breaker: opens after N consecutive failures for T seconds (05 §8).

Process-wide (shared by every run in the worker). After T seconds one trial call is let
through (half-open); success closes the breaker, failure re-opens it.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field

from .config import BreakerPolicy


@dataclass
class _State:
    failures: int = 0
    opened_at: float | None = None
    trial_in_flight: bool = False


@dataclass
class CircuitBreakers:
    policy: BreakerPolicy = field(default_factory=BreakerPolicy)
    clock: callable = field(default=time.monotonic, repr=False)
    _states: dict[str, _State] = field(default_factory=dict, repr=False)

    def _s(self, provider: str) -> _State:
        return self._states.setdefault(provider, _State())

    def allow(self, provider: str) -> bool:
        s = self._s(provider)
        if s.opened_at is None:
            return True
        if self.clock() - s.opened_at < self.policy.open_seconds:
            return False
        if s.trial_in_flight:
            return False
        s.trial_in_flight = True  # half-open: one trial call
        return True

    def success(self, provider: str) -> None:
        s = self._s(provider)
        s.failures, s.opened_at, s.trial_in_flight = 0, None, False

    def failure(self, provider: str) -> None:
        s = self._s(provider)
        s.failures += 1
        if s.trial_in_flight or s.failures >= self.policy.failure_threshold:
            s.opened_at = self.clock()
        s.trial_in_flight = False

    def is_open(self, provider: str) -> bool:
        s = self._s(provider)
        return s.opened_at is not None and self.clock() - s.opened_at < self.policy.open_seconds

"""Per-provider circuit breakers (05 §8), built on pybreaker.

One pybreaker.CircuitBreaker per provider, shared by every run in the worker: it opens after
`failure_threshold` consecutive counted failures, rejects calls for `open_seconds`, then lets one
trial call through (half-open). Failures that say nothing about provider health (SAFETY_BLOCK,
CONTEXT_LENGTH, INVALID_OUTPUT) are excluded and do not count.
"""
from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

import pybreaker

from .config import BreakerPolicy
from .types import BREAKER_COUNTS, ProviderError


class CircuitOpen(Exception):
    """Raised instead of calling a provider whose breaker is open. No call is made or recorded."""


def _not_a_health_signal(exc: BaseException) -> bool:
    return not (isinstance(exc, ProviderError) and exc.kind in BREAKER_COUNTS)


@dataclass
class CircuitBreakers:
    policy: BreakerPolicy = field(default_factory=BreakerPolicy)
    _by_provider: dict[str, pybreaker.CircuitBreaker] = field(default_factory=dict, repr=False)

    def _b(self, provider: str) -> pybreaker.CircuitBreaker:
        if provider not in self._by_provider:
            self._by_provider[provider] = pybreaker.CircuitBreaker(
                fail_max=self.policy.failure_threshold, reset_timeout=self.policy.open_seconds,
                exclude=[_not_a_health_signal], throw_new_error_on_trip=False, name=provider)
        return self._by_provider[provider]

    @contextmanager
    def calling(self, provider: str):
        """Wrap exactly one provider call. Raises CircuitOpen if the breaker rejects it."""
        b = self._b(provider)
        try:
            ctx = b.calling()
            ctx.__enter__()
        except pybreaker.CircuitBreakerError:
            raise CircuitOpen(provider) from None
        try:
            yield
        except BaseException as exc:
            ctx.__exit__(type(exc), exc, exc.__traceback__)
            raise
        else:
            ctx.__exit__(None, None, None)

    def is_open(self, provider: str) -> bool:
        return self._b(provider).current_state == pybreaker.STATE_OPEN

    def age_open_state(self, provider: str, seconds: float) -> None:
        """Test helper: pretend the breaker opened `seconds` earlier (pybreaker uses wall-clock time)."""
        storage = self._b(provider)._state_storage
        storage.opened_at = datetime.now(timezone.utc) - timedelta(seconds=seconds)

"""Run budget (BR-10). Checked BEFORE every call, counting calls already in flight.

The AI-01 spike showed several fan-out tasks are in flight at once, so a plain
"used < max" check would overshoot. Each call reserves a slot first and settles after.
The worker seeds used_* from run.usage when it resumes a run.
"""
from __future__ import annotations

import asyncio
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field

from .types import BudgetExceeded


@dataclass
class Reservation:
    tokens: int
    settled: bool = False


@dataclass
class Budget:
    max_calls: int
    max_tokens: int
    deadline_at: float | None = None   # epoch seconds (wall-clock deadline)
    used_calls: int = 0
    used_tokens: int = 0
    clock: callable = field(default=time.time, repr=False)
    persist: Callable[[int, int], Awaitable[None]] | None = field(default=None, repr=False)
    _inflight_calls: int = field(default=0, repr=False)
    _inflight_tokens: int = field(default=0, repr=False)
    _lock: asyncio.Lock = field(default_factory=asyncio.Lock, repr=False)

    async def reserve(self, est_tokens: int) -> Reservation:
        async with self._lock:
            if self.deadline_at is not None and self.clock() >= self.deadline_at:
                raise BudgetExceeded("deadline")
            if self.used_calls + self._inflight_calls + 1 > self.max_calls:
                raise BudgetExceeded("calls")
            if self.used_tokens + self._inflight_tokens + est_tokens > self.max_tokens:
                raise BudgetExceeded("tokens")
            if self.persist is not None:
                await self.persist(
                    self.used_calls + self._inflight_calls + 1,
                    self.used_tokens + self._inflight_tokens + est_tokens,
                )
            self._inflight_calls += 1
            self._inflight_tokens += est_tokens
            return Reservation(tokens=est_tokens)

    async def settle(self, r: Reservation, actual_tokens: int, counted: bool = True) -> None:
        """Release the reservation and charge what was really used. counted=False for cache hits."""
        async with self._lock:
            if r.settled:
                return
            r.settled = True
            self._inflight_calls -= 1
            self._inflight_tokens -= r.tokens
            if counted:
                self.used_calls += 1
                self.used_tokens += actual_tokens
            if self.persist is not None:
                await self.persist(
                    self.used_calls + self._inflight_calls, self.used_tokens + self._inflight_tokens,
                )

    def snapshot(self) -> dict:
        """Payload for the budget.updated event."""
        return {"used_calls": self.used_calls, "max_calls": self.max_calls,
                "used_tokens": self.used_tokens, "max_tokens": self.max_tokens}


def estimate_tokens(chars: int, max_output_tokens: int) -> int:
    """Rough pre-call estimate: ~4 chars per token plus the output ceiling."""
    return chars // 4 + max_output_tokens

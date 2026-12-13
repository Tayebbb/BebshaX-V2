"""EV-06 demo fault flag: admin-only, environment-gated provider fault injection (08 §7, 07 §6).

Used once in the demo to show failover live. Rules (09 EV-06 acceptance):
  - disabled unless BEBSHAX_FAULT_FLAG=1 is set for the process (default off, also off in tests);
  - refused when BEBSHAX_ENV=production unless BEBSHAX_FAULT_FLAG_ALLOW_PROD=1 is also set
    (the demo deployment sets both explicitly for the demo window only);
  - only an admin may arm it (the API passes the authenticated principal's admin bit, BE-02/BE-04);
  - every arming is recorded as a run event `fault.injected` before any fault fires, so the
    recording, the run view and any REPLAY show that the failure was injected, not organic.

The flag wraps the run's primary provider: the next `calls` model calls raise the chosen
FailureKind, then the provider behaves normally. Failover, `degraded` and `model.degraded` are
the gateway's normal behaviour (BR-11); nothing here fakes them.
"""

from __future__ import annotations

import os
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass, field
from typing import Any

from bebshax.llm.types import FailureKind, ProviderError

FAULT_EVENT = "fault.injected"
ALLOWED_KINDS = frozenset({FailureKind.RATE_LIMIT, FailureKind.TIMEOUT, FailureKind.SERVER})

Emit = Callable[[str, dict[str, Any]], Awaitable[None]]


class FaultFlagRefused(PermissionError):
    """The flag is disabled in this environment or the caller is not an admin."""


@dataclass
class _Armed:
    kind: FailureKind
    remaining: int


@dataclass
class FaultFlag:
    enabled: bool = False
    _armed: dict[str, _Armed] = field(default_factory=dict)

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> FaultFlag:
        env = os.environ if env is None else env
        on = env.get("BEBSHAX_FAULT_FLAG", "").strip() == "1"
        if env.get("BEBSHAX_ENV", "").strip().lower() == "production":
            on = on and env.get("BEBSHAX_FAULT_FLAG_ALLOW_PROD", "").strip() == "1"
        return cls(enabled=on)

    async def arm(
        self,
        run_id: str,
        *,
        actor_id: str,
        actor_is_admin: bool,
        emit: Emit,
        kind: FailureKind = FailureKind.RATE_LIMIT,
        calls: int = 3,
    ) -> None:
        if not self.enabled:
            raise FaultFlagRefused("fault flag is disabled in this environment")
        if not actor_is_admin:
            raise FaultFlagRefused("only an admin can inject faults")
        if kind not in ALLOWED_KINDS:
            raise ValueError(f"kind must be one of {sorted(k.value for k in ALLOWED_KINDS)}")
        if not 1 <= calls <= 50:
            raise ValueError("calls must be 1..50")
        # Audit first: if the event cannot be written, nothing is armed.
        await emit(FAULT_EVENT, {"kind": kind.value, "calls": calls, "actor_id": actor_id})
        self._armed[run_id] = _Armed(kind, calls)

    def armed(self, run_id: str) -> bool:
        a = self._armed.get(run_id)
        return a is not None and a.remaining > 0

    def take(self, run_id: str) -> FailureKind | None:
        a = self._armed.get(run_id)
        if a is None or a.remaining <= 0:
            return None
        a.remaining -= 1
        return a.kind

    def wrap(self, provider: Any, run_id: str) -> Any:
        return _FaultingProvider(provider, self, run_id)


@dataclass
class _FaultingProvider:
    inner: Any
    flag: FaultFlag
    run_id: str

    @property
    def name(self) -> str:
        return self.inner.name

    async def generate(self, model: str, req: Any) -> Any:
        kind = self.flag.take(self.run_id)
        if kind is not None:
            raise ProviderError(kind, "injected by the admin fault flag (EV-06)")
        return await self.inner.generate(model, req)

    async def embed(self, model: str, texts: list[str]) -> Any:
        return await self.inner.embed(model, texts)

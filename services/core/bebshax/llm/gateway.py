"""Model gateway (AI-02, 05 §8). The only way nodes reach a model.

generate(req, ctx):
  1. REPLAY -> refuse. LOCAL -> run is degraded.
  2. Cache rules (temperature 0 only; never persona sampling). Cache hit -> return, recorded.
  3. For each route (primary first; later routes only if ctx.allow_failover):
       circuit breaker -> budget reservation -> provider call
       RATE_LIMIT / TIMEOUT / SERVER -> retry with backoff on the same provider
       QUOTA / AUTH -> straight to the next route
       SAFETY_BLOCK / CONTEXT_LENGTH -> raise (switching provider will not fix the prompt)
     Serving from a non-primary route sets ctx.degraded and emits model.degraded once (BR-11).
  4. Structured output: parse + validate against the schema; on failure re-prompt with the
     error, at most `max_repairs` times (Planner 2, others 1), then InvalidOutput. Never coerce.
  5. Every provider attempt and every cache hit writes one CallRecord (model_call row).
"""
from __future__ import annotations

import asyncio
import json
import random
import time
from dataclasses import dataclass, field
from typing import Any, Awaitable, Callable

from jsonschema import Draft202012Validator

from .breaker import CircuitBreakers
from .budget import estimate_tokens
from .cache import Cache, InMemoryCache, cache_key
from .config import GatewayConfig, Route
from .providers.base import Provider, messages_text_len
from .recorder import CallRecorder, InMemoryRecorder
from .types import (
    BREAKER_COUNTS, FAILOVER_ON, RETRYABLE, CallRecord, EmbedResult, FailureKind, InvalidOutput, Mode,
    ModelRequest, ModelResult, ProviderError, ProviderResult, ProviderUnavailable, ReplayModeError, RunContext, Tier,
)


@dataclass
class _Served:
    result: Any
    route: Route
    latency_ms: int
    is_failover: bool


@dataclass
class Gateway:
    config: GatewayConfig
    providers: dict[str, Provider]
    recorder: CallRecorder = field(default_factory=InMemoryRecorder)
    cache: Cache | None = None
    breakers: CircuitBreakers | None = None
    sleep: Callable[[float], Awaitable[None]] = asyncio.sleep
    rand: Callable[[], float] = random.random
    clock: Callable[[], float] = time.monotonic
    _validators: dict[str, Draft202012Validator] = field(default_factory=dict, repr=False)

    def __post_init__(self) -> None:
        if self.cache is None:
            self.cache = InMemoryCache(ttl_s=self.config.cache_ttl_s)
        if self.breakers is None:
            self.breakers = CircuitBreakers(self.config.breaker)

    # ---------------- public API ----------------

    async def generate(self, req: ModelRequest, ctx: RunContext, max_repairs: int = 1) -> ModelResult:
        routes = self._routes(req.tier, ctx)
        self._check_cache_rules(req)

        key = cache_key(routes[0].model, req) if req.cache else None
        if key:
            hit = await self.cache.get(key)
            if hit is not None:
                await self._record(ctx, req.prompt_id, req.step_key, routes[0], hit, 0, "ok", None, cache_hit=True)
                return self._result(req, hit, self._parse(req, hit.text), routes[0], 0, cache_hit=True, ctx=ctx)

        current, repairs = req, 0
        while True:
            served = await self._with_failover(
                ctx, routes, current.prompt_id, current.step_key,
                estimate_tokens(messages_text_len(current), current.max_output_tokens),
                lambda p, model, r=current: p.generate(model, r))
            pr: ProviderResult = served.result
            try:
                data = self._parse(current, pr.text)
            except _BadOutput as bad:
                await self._record(ctx, current.prompt_id, current.step_key, served.route, pr, served.latency_ms,
                                   "invalid_output", FailureKind.INVALID_OUTPUT, failover=served.is_failover)
                if repairs >= max_repairs:
                    raise InvalidOutput(f"{req.prompt_id}: output failed schema after {repairs} repair(s): {bad}") from None
                repairs += 1
                current = _repair_request(current, pr.text, str(bad))
                continue
            await self._record(ctx, current.prompt_id, current.step_key, served.route, pr, served.latency_ms,
                               "ok", None, failover=served.is_failover)
            if key and not served.is_failover and repairs == 0:
                await self.cache.put(key, pr)
            res = self._result(req, pr, data, served.route, served.latency_ms, cache_hit=False, ctx=ctx)
            res.repairs = repairs
            return res

    async def embed(self, texts: list[str], ctx: RunContext, step_key: str | None = None,
                    prompt_id: str = "embed@1") -> EmbedResult:
        routes = self._routes(Tier.EMBED, ctx)
        served = await self._with_failover(ctx, routes, prompt_id, step_key, sum(len(t) for t in texts) // 4 + 1,
                                           lambda p, model: p.embed(model, texts))
        er: EmbedResult = served.result
        await self._record(ctx, prompt_id, step_key, served.route, ProviderResult("", er.tokens_in, 0),
                           served.latency_ms, "ok", None, failover=served.is_failover)
        return er

    # ---------------- internals ----------------

    def _routes(self, tier: Tier, ctx: RunContext) -> list[Route]:
        if ctx.mode is Mode.REPLAY:
            raise ReplayModeError("REPLAY runs never call models")
        if ctx.mode is Mode.LOCAL:
            ctx.degraded = True  # LOCAL is always labelled degraded (05 §8)
        return self.config.routes_for(ctx.mode, tier)

    def _check_cache_rules(self, req: ModelRequest) -> None:
        if not req.cache:
            return
        if req.temperature != 0:
            raise ValueError(f"{req.prompt_id}: only temperature-0 calls may be cached")
        if req.prompt_id.startswith(self.config.never_cache_prefixes):
            raise ValueError(f"{req.prompt_id}: persona sampling must never be cached (S2)")

    async def _with_failover(self, ctx: RunContext, routes: list[Route], prompt_id: str, step_key: str | None,
                             est_tokens: int, call: Callable[[Provider, str], Awaitable[Any]]) -> _Served:
        first_failure: FailureKind | None = None
        last: ProviderError | None = None
        for idx, route in enumerate(routes):
            if idx > 0 and not ctx.allow_failover:
                break
            provider = self.providers[route.provider]
            for attempt in range(self.config.retry.max_attempts):
                if not self.breakers.allow(route.provider):
                    last = ProviderError(FailureKind.SERVER, f"circuit open for {route.provider}")
                    first_failure = first_failure or FailureKind.SERVER
                    break
                reservation = await ctx.budget.reserve(est_tokens)  # may raise BudgetExceeded
                t0 = self.clock()
                try:
                    result = await call(provider, route.model)
                except ProviderError as err:
                    ms = int((self.clock() - t0) * 1000)
                    await ctx.budget.settle(reservation, 0)  # a failed call still counts as a call
                    await self._record(ctx, prompt_id, step_key, route, ProviderResult("", 0, 0), ms,
                                       "error", err.kind, failover=idx > 0)
                    if err.kind in BREAKER_COUNTS:
                        self.breakers.failure(route.provider)
                    else:
                        self.breakers.success(route.provider)  # provider is up; the request was the problem
                    first_failure = first_failure or err.kind
                    last = err
                    if err.kind not in FAILOVER_ON:
                        raise err  # SAFETY_BLOCK / CONTEXT_LENGTH / INVALID_OUTPUT: another provider will not help
                    if err.kind not in RETRYABLE:
                        break  # QUOTA / AUTH: go to the next route
                    if attempt + 1 < self.config.retry.max_attempts:
                        await self.sleep(self._backoff(attempt, err.retry_after_s))
                    continue
                except BaseException:
                    await ctx.budget.settle(reservation, 0, counted=False)
                    raise
                ms = int((self.clock() - t0) * 1000)
                self.breakers.success(route.provider)
                await ctx.budget.settle(reservation, _tokens(result))
                if idx > 0:
                    await self._mark_degraded(ctx, routes[0].provider, route.provider, first_failure or FailureKind.SERVER)
                return _Served(result, route, ms, idx > 0)
        kind = last.kind if last else FailureKind.SERVER
        raise ProviderUnavailable(kind, f"{prompt_id}: no provider available ({last})")

    def _backoff(self, attempt: int, retry_after_s: float | None) -> float:
        if retry_after_s is not None:
            return min(retry_after_s, self.config.retry.max_delay_s)
        base = min(self.config.retry.max_delay_s, self.config.retry.base_delay_s * (2 ** attempt))
        return base * (0.5 + 0.5 * self.rand())  # jitter

    async def _mark_degraded(self, ctx: RunContext, frm: str, to: str, reason: FailureKind) -> None:
        ctx.degraded = True
        if (frm, to) in ctx._degraded_announced:
            return
        ctx._degraded_announced.add((frm, to))
        await ctx.on_event("model.degraded", {"from_provider": frm, "to_provider": to, "reason": reason.value})

    def _parse(self, req: ModelRequest, text: str) -> Any:
        if req.schema is None:
            return text
        try:
            data = json.loads(text)
        except json.JSONDecodeError as e:
            raise _BadOutput(f"not valid JSON ({e.msg} at {e.pos})") from None
        v = self._validator(req.schema)
        errs = sorted(v.iter_errors(data), key=lambda e: list(e.absolute_path))
        if errs:
            e = errs[0]
            raise _BadOutput(f"{'/'.join(map(str, e.absolute_path)) or '<root>'}: {e.message[:200]}")
        return data

    def _validator(self, schema: dict) -> Draft202012Validator:
        k = json.dumps(schema, sort_keys=True)
        if k not in self._validators:
            self._validators[k] = Draft202012Validator(schema)
        return self._validators[k]

    async def _record(self, ctx: RunContext, prompt_id: str, step_key: str | None, route: Route, pr: ProviderResult,
                      latency_ms: int, status: str, kind: FailureKind | None, *, cache_hit: bool = False,
                      failover: bool = False) -> None:
        await self.recorder.record(CallRecord(
            run_id=ctx.run_id, step_key=step_key, provider=route.provider, model=route.model, prompt_id=prompt_id,
            tokens_in=0 if cache_hit else pr.tokens_in, tokens_out=0 if cache_hit else pr.tokens_out,
            latency_ms=latency_ms, status=status, failure_kind=kind, cache_hit=cache_hit,
            degraded=ctx.degraded or failover,
            est_cost_micros=0 if cache_hit else self.config.cost_micros(route.model, pr.tokens_in, pr.tokens_out)))

    def _result(self, req: ModelRequest, pr: ProviderResult, data: Any, route: Route, ms: int, *, cache_hit: bool,
                ctx: RunContext) -> ModelResult:
        return ModelResult(data=data, text=pr.text, provider=route.provider, model=route.model,
                           tokens_in=pr.tokens_in, tokens_out=pr.tokens_out, latency_ms=ms,
                           cache_hit=cache_hit, degraded=ctx.degraded)


class _BadOutput(Exception):
    pass


def _tokens(result: Any) -> int:
    if isinstance(result, ProviderResult):
        return result.tokens_in + result.tokens_out
    if isinstance(result, EmbedResult):
        return result.tokens_in
    return 0


def _repair_request(req: ModelRequest, bad_text: str, error: str) -> ModelRequest:
    from dataclasses import replace
    msgs = req.messages + (
        {"role": "assistant", "content": bad_text[:4000]},
        {"role": "user", "content": "Your previous reply did not match the required JSON schema: "
                                    f"{error}. Reply again with only the corrected JSON, nothing else."},
    )
    return replace(req, messages=msgs, cache=False)

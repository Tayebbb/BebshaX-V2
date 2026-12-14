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
from contextlib import asynccontextmanager
import json
import random
import time
from dataclasses import dataclass, field
from typing import Any, Awaitable, Callable

from aiolimiter import AsyncLimiter
from jsonschema import Draft202012Validator
from tenacity import AsyncRetrying, RetryCallState, retry_if_exception, stop_after_attempt

from .breaker import CircuitBreakers, CircuitOpen
from .budget import estimate_tokens
from .cache import Cache, InMemoryCache, cache_key
from .config import GatewayConfig, Route
from .providers.base import Provider, messages_text_len
from .recorder import CallRecorder, InMemoryRecorder
from .types import (
    FAILOVER_ON, RETRYABLE, CallRecord, EmbedResult, FailureKind, InvalidOutput, Mode,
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
    _limits: dict[tuple[str, int], tuple[asyncio.Semaphore | None, AsyncLimiter | None]] = field(
        default_factory=dict, repr=False)

    def __post_init__(self) -> None:
        if self.cache is None:
            self.cache = InMemoryCache(ttl_s=self.config.cache_ttl_s)
        if self.breakers is None:
            self.breakers = CircuitBreakers(self.config.breaker)

    # ---------------- public API ----------------

    async def generate(self, req: ModelRequest, ctx: RunContext, max_repairs: int = 1,
                       check: Callable[[Any], list[str]] | None = None) -> ModelResult:
        """`check` adds the cross-field rules a JSON Schema cannot express. A non-empty result
        counts as invalid output and gets the same repair re-prompt as a schema error."""
        routes = self._routes(req.tier, ctx)
        self._check_cache_rules(req)

        key = cache_key(routes[0].model, req) if req.cache else None
        if key:
            hit = await self.cache.get(key)
            if hit is not None:
                await self._record(ctx, req.prompt_id, req.step_key, routes[0], hit, 0, "ok", None, cache_hit=True)
                return self._result(req, hit, self._parse(req, hit.text, check), routes[0], 0, cache_hit=True, ctx=ctx)

        current, repairs = req, 0
        while True:
            served = await self._with_failover(
                ctx, routes, current.prompt_id, current.step_key,
                estimate_tokens(messages_text_len(current), current.max_output_tokens),
                lambda p, model, r=current: p.generate(model, r))
            pr: ProviderResult = served.result
            try:
                data = self._parse(current, pr.text, check)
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
                    prompt_id: str = "embed@1", *, required_route: Route | None = None,
                    validate: Callable[[EmbedResult], None] | None = None) -> EmbedResult:
        routes = self._routes(Tier.EMBED, ctx)
        if required_route is not None:
            routes = [route for route in routes if route == required_route][:1]

        async def embed(provider: Provider, model: str) -> EmbedResult:
            try:
                result = await provider.embed(model, texts)
                if validate is not None:
                    validate(result)
            except ProviderError as error:
                # A provider may echo evidence in its diagnostic.
                raise ProviderError(error.kind, "Embedding request failed.", error.retry_after_s) from None
            return result

        served = await self._with_failover(ctx, routes, prompt_id, step_key,
                                           sum(len(t) for t in texts) // 4 + 1, embed)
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
        failures: list[ProviderError] = []
        for idx, route in enumerate(routes):
            if idx > 0 and not ctx.allow_failover:
                break
            provider = self.providers[route.provider]
            retrying = AsyncRetrying(
                stop=stop_after_attempt(self.config.retry.max_attempts),
                retry=retry_if_exception(lambda e: isinstance(e, ProviderError) and e.kind in RETRYABLE),
                wait=self._backoff, sleep=self.sleep, reraise=True)
            try:
                async for attempt in retrying:
                    with attempt:
                        result, ms = await self._attempt(ctx, route, provider, idx, prompt_id, step_key,
                                                         est_tokens, call, failures)
            except CircuitOpen:
                failures.append(ProviderError(FailureKind.SERVER, f"circuit open for {route.provider}"))
                continue
            except ProviderError as err:
                if err.kind not in FAILOVER_ON:
                    raise  # SAFETY_BLOCK / CONTEXT_LENGTH / INVALID_OUTPUT: another provider will not help
                continue  # retries used up, or QUOTA / AUTH: go to the next route
            if idx > 0:
                await self._mark_degraded(ctx, routes[0].provider, route.provider, failures[0].kind)
            return _Served(result, route, ms, idx > 0)
        last = failures[-1] if failures else None
        raise ProviderUnavailable(last.kind if last else FailureKind.SERVER,
                                  f"{prompt_id}: no provider available ({last})")

    async def _attempt(self, ctx: RunContext, route: Route, provider: Provider, idx: int, prompt_id: str,
                       step_key: str | None, est_tokens: int, call: Callable[[Provider, str], Awaitable[Any]],
                       failures: list[ProviderError]) -> tuple[Any, int]:
        """One provider call inside the provider's circuit breaker, with a budget reservation."""
        reservation = await ctx.budget.reserve(est_tokens)  # may raise BudgetExceeded
        t0 = self.clock()
        try:
            async with self._throttle(route.provider):
                with self.breakers.calling(route.provider):
                    result = await call(provider, route.model)
        except CircuitOpen:
            await ctx.budget.settle(reservation, 0, counted=False)  # nothing was sent
            raise
        except ProviderError as err:
            await ctx.budget.settle(reservation, 0)  # a failed call still counts as a call
            await self._record(ctx, prompt_id, step_key, route, ProviderResult("", 0, 0),
                               int((self.clock() - t0) * 1000), "error", err.kind, failover=idx > 0)
            failures.append(err)
            raise
        except BaseException:
            await ctx.budget.settle(reservation, 0, counted=False)
            raise
        await ctx.budget.settle(reservation, _tokens(result))
        return result, int((self.clock() - t0) * 1000)

    @asynccontextmanager
    async def _throttle(self, provider: str):
        """Per-provider concurrency (asyncio.Semaphore) and requests-per-minute (aiolimiter).
        Both are created per event loop: neither may be shared across loops."""
        key = (provider, id(asyncio.get_running_loop()))
        if key not in self._limits:
            n, rpm = self.config.max_concurrent.get(provider), self.config.rpm.get(provider)
            self._limits[key] = (asyncio.Semaphore(n) if n else None, AsyncLimiter(rpm, 60) if rpm else None)
        sem, limiter = self._limits[key]
        if limiter:
            await limiter.acquire()
        if sem:
            async with sem:
                yield
        else:
            yield

    def _backoff(self, retry_state: RetryCallState) -> float:
        """tenacity wait: the provider's Retry-After if it sent one, else capped exponential with jitter."""
        err = retry_state.outcome.exception() if retry_state.outcome else None
        if isinstance(err, ProviderError) and err.retry_after_s is not None:
            return min(err.retry_after_s, self.config.retry.max_delay_s)
        n = retry_state.attempt_number - 1
        base = min(self.config.retry.max_delay_s, self.config.retry.base_delay_s * (2 ** n))
        return base * (0.5 + 0.5 * self.rand())  # "equal jitter": never less than half the base delay

    async def _mark_degraded(self, ctx: RunContext, frm: str, to: str, reason: FailureKind) -> None:
        ctx.degraded = True
        if (frm, to) in ctx._degraded_announced:
            return
        ctx._degraded_announced.add((frm, to))
        await ctx.on_event("model.degraded", {"from_provider": frm, "to_provider": to, "reason": reason.value})

    def _parse(self, req: ModelRequest, text: str, check: Callable[[Any], list[str]] | None = None) -> Any:
        if req.schema is None:
            return text
        try:
            data = json.loads(text)
        except json.JSONDecodeError as e:
            raise _BadOutput(f"not valid JSON ({e.msg} at {e.pos})") from None
        v = self._validator(req.schema)
        errs = sorted(v.iter_errors(data), key=lambda e: list(e.absolute_path))
        if errs:
            problems = [
                f"{'/'.join(map(str, error.absolute_path)) or '<root>'}: {error.message[:200]}"
                for error in errs[:24]
            ]
            raise _BadOutput("; ".join(problems))
        problems = check(data) if check else []
        if problems:
            raise _BadOutput("; ".join(p[:200] for p in problems[:5]))
        return data

    def _validator(self, schema: dict) -> Draft202012Validator:
        k = json.dumps(schema, sort_keys=True)
        if k not in self._validators:
            self._validators[k] = Draft202012Validator(schema)
        return self._validators[k]

    async def _record(self, ctx: RunContext, prompt_id: str, step_key: str | None, route: Route, pr: ProviderResult,
                      latency_ms: int, status: str, kind: FailureKind | None, *, cache_hit: bool = False,
                      failover: bool = False) -> None:
        if ctx.run_id is None:
            return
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
        {"role": "user", "content": "Your previous reply was not valid for this task: "
                                    f"{error}. Reply again with only the corrected JSON, nothing else."},
    )
    return replace(req, messages=msgs, cache=False)

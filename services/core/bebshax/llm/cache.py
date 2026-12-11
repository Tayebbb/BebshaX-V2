"""Prompt/response cache (05 §7).

Only deterministic calls (temperature 0) may be cached; persona sampling never is (S2).
Key = hash(model, prompt_id@version, system, messages, schema, seed). Only results from the
PRIMARY route are stored, so a degraded answer never leaks into a later healthy run.
InMemoryCache wraps cachetools.TTLCache (dev, tests, single worker); production uses a
Postgres-backed store implementing the same protocol.
"""
from __future__ import annotations

import hashlib
import json
import time
from typing import Callable, Protocol

from cachetools import TTLCache

from .types import ModelRequest, ProviderResult


def cache_key(model: str, req: ModelRequest) -> str:
    body = json.dumps({
        "model": model, "prompt_id": req.prompt_id, "system": req.system,
        "messages": list(req.messages), "schema": req.schema, "seed": req.seed,
        "max_output_tokens": req.max_output_tokens,
    }, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(body.encode("utf-8")).hexdigest()


class Cache(Protocol):
    async def get(self, key: str) -> ProviderResult | None: ...
    async def put(self, key: str, value: ProviderResult) -> None: ...


class InMemoryCache:
    def __init__(self, ttl_s: float = 7 * 24 * 3600, maxsize: int = 10_000, clock: Callable[[], float] = time.monotonic):
        self._c: TTLCache = TTLCache(maxsize=maxsize, ttl=ttl_s, timer=clock)

    async def get(self, key: str) -> ProviderResult | None:
        return self._c.get(key)

    async def put(self, key: str, value: ProviderResult) -> None:
        self._c[key] = value

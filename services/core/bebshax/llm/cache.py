"""Prompt/response cache (05 §7).

Only deterministic calls (temperature 0) may be cached; persona sampling never is (S2).
Key = hash(model, prompt_id@version, system, messages, schema, seed). Only results from the
PRIMARY route are stored, so a degraded answer never leaks into a later healthy run.
The in-memory store is for tests and dev; production uses a Postgres-backed store (same protocol).
"""
from __future__ import annotations

import hashlib
import json
import time
from dataclasses import dataclass, field
from typing import Protocol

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


@dataclass
class InMemoryCache:
    ttl_s: float = 7 * 24 * 3600
    clock: callable = field(default=time.time, repr=False)
    _d: dict[str, tuple[float, ProviderResult]] = field(default_factory=dict, repr=False)

    async def get(self, key: str) -> ProviderResult | None:
        hit = self._d.get(key)
        if not hit:
            return None
        stored_at, value = hit
        if self.clock() - stored_at > self.ttl_s:
            del self._d[key]
            return None
        return value

    async def put(self, key: str, value: ProviderResult) -> None:
        self._d[key] = (self.clock(), value)

"""FAKE provider: deterministic fixtures for tests, CI and the walking skeleton (AI-03).

Responses are looked up by prompt_id (exact, then the part before "@"), and may be a fixed
value or a callable(req) -> value. A script of failures can be queued to exercise retries,
failover and repair. Every call is logged in `.calls` so tests can count them.
"""
from __future__ import annotations

import json
import zlib
from collections import deque
from dataclasses import dataclass, field
from typing import Any, Callable

from ..types import EmbedResult, FailureKind, ModelRequest, ProviderError, ProviderResult
from .base import messages_text_len


@dataclass
class FakeProvider:
    name: str = "fake"
    responses: dict[str, Any] = field(default_factory=dict)
    default: Any = None
    embed_dim: int = 8
    calls: list[tuple[str, ModelRequest | None]] = field(default_factory=list)
    _script: deque = field(default_factory=deque)

    def fail_next(self, *kinds: FailureKind | str) -> "FakeProvider":
        """Queue outcomes for the next calls: a FailureKind raises, the string "invalid" returns
        non-JSON text, and "ok" behaves normally."""
        self._script.extend(kinds)
        return self

    def _value(self, req: ModelRequest) -> Any:
        key = req.prompt_id if req.prompt_id in self.responses else req.prompt_id.split("@")[0]
        v = self.responses.get(key, self.default)
        return v(req) if callable(v) else v

    async def generate(self, model: str, req: ModelRequest) -> ProviderResult:
        self.calls.append((model, req))
        step = self._script.popleft() if self._script else "ok"
        if isinstance(step, FailureKind):
            raise ProviderError(step, "scripted failure")
        if step == "invalid":
            text = '{"not": "what the schema wants"'
        else:
            v = self._value(req)
            text = v if isinstance(v, str) else json.dumps(v, ensure_ascii=False)
        return ProviderResult(text=text, tokens_in=messages_text_len(req) // 4 + 1, tokens_out=len(text) // 4 + 1)

    async def embed(self, model: str, texts: list[str]) -> EmbedResult:
        self.calls.append((model, None))
        step = self._script.popleft() if self._script else "ok"
        if isinstance(step, FailureKind):
            raise ProviderError(step, "scripted failure")
        # crc32, not hash(): str hashes change between processes, and FAKE output must be stable.
        vecs = [[((zlib.crc32(t.encode("utf-8")) >> (4 * i)) & 0xF) / 15.0 for i in range(self.embed_dim)] for t in texts]
        return EmbedResult(vectors=vecs, tokens_in=sum(len(t) for t in texts) // 4 + 1)


def scripted(fn: Callable[[ModelRequest], Any]) -> Callable[[ModelRequest], Any]:
    """Marker for readability in fixtures: a response computed from the request."""
    return fn

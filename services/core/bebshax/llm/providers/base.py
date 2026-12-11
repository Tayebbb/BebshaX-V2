"""Provider adapter protocol. Adapters translate one request into one provider call and
raise ProviderError with a FailureKind; they do no retries, failover or accounting."""
from __future__ import annotations

import asyncio
from typing import Protocol

from ..types import EmbedResult, FailureKind, ModelRequest, ProviderError, ProviderResult


class Provider(Protocol):
    name: str

    async def generate(self, model: str, req: ModelRequest) -> ProviderResult: ...

    async def embed(self, model: str, texts: list[str]) -> EmbedResult: ...


def kind_from_http(status: int | None, message: str = "") -> FailureKind:
    """Shared HTTP-status mapping. Message hints separate QUOTA from RATE_LIMIT and spot
    context-length errors, which providers report as 400/429 with different wording."""
    m = message.lower()
    if status == 429 or "resource_exhausted" in m or "rate limit" in m:
        return FailureKind.QUOTA if ("quota" in m or "per day" in m or "billing" in m) else FailureKind.RATE_LIMIT
    if status in (401, 403) or "api key" in m or "permission" in m:
        return FailureKind.AUTH
    if status in (408, 504) or "timeout" in m or "deadline" in m:
        return FailureKind.TIMEOUT
    if status == 400 and ("token" in m and ("exceed" in m or "limit" in m or "too long" in m) or "context" in m):
        return FailureKind.CONTEXT_LENGTH
    if "safety" in m or "blocked" in m or "content policy" in m:
        return FailureKind.SAFETY_BLOCK
    if status is not None and 500 <= status < 600:
        return FailureKind.SERVER
    return FailureKind.SERVER


def classify_common(exc: BaseException) -> ProviderError | None:
    """Errors any adapter can see (Python-level timeouts and connection drops)."""
    if isinstance(exc, ProviderError):
        return exc
    if isinstance(exc, (asyncio.TimeoutError, TimeoutError)):
        return ProviderError(FailureKind.TIMEOUT, str(exc) or "timed out")
    if isinstance(exc, (ConnectionError, OSError)):
        return ProviderError(FailureKind.SERVER, f"connection error: {exc}")
    return None


def messages_text_len(req: ModelRequest) -> int:
    return len(req.system) + sum(len(m.get("content", "")) for m in req.messages)

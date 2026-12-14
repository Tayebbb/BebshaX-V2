"""Gemini adapter (primary, ADR-002) using the official google-genai SDK.

Structured output uses response_mime_type=application/json + response_json_schema, so the
contracts/agent/*.schema.json files are passed as-is. The SDK is imported lazily for FAKE runs. Not yet exercised against the live API: needs GEMINI_API_KEY.
"""
from __future__ import annotations

import asyncio
import os
import re
from dataclasses import dataclass, field

from ..types import EmbedResult, FailureKind, ModelRequest, ProviderError, ProviderResult
from .base import classify_common, kind_from_http


_RETRY_DELAY = re.compile(r"retryDelay['\"]?\s*[:=]\s*['\"]?(\d+(?:\.\d+)?)s")


def classify(exc: BaseException) -> ProviderError:
    """Map google-genai errors (errors.APIError: .code = HTTP status, .status, .message, .details).

    Gemini returns 429 RESOURCE_EXHAUSTED for both per-minute limits and daily quota, often with
    the same "exceeded your current quota" wording. The quota id in `details` tells them apart:
    a *PerDay* limit is QUOTA (fail over), anything else is RATE_LIMIT (retry after retryDelay).
    """
    common = classify_common(exc)
    if common:
        return common
    code = getattr(exc, "code", None)
    msg = f"{getattr(exc, 'status', '') or ''} {getattr(exc, 'message', '') or exc}".strip()
    details = str(getattr(exc, "details", "") or "")
    if code == 429:
        m = _RETRY_DELAY.search(details)
        retry_after = float(m.group(1)) if m else None
        kind = FailureKind.QUOTA if "perday" in (details + msg).lower().replace(" ", "") else FailureKind.RATE_LIMIT
        return ProviderError(kind, msg[:300], retry_after_s=retry_after)
    return ProviderError(kind_from_http(code if isinstance(code, int) else None, msg), msg[:300])


@dataclass
class GeminiProvider:
    name: str = "gemini"
    api_key: str | None = None
    _client: object = field(default=None, repr=False)

    def _c(self):
        if self._client is None:
            from google import genai  # lazy
            key = self.api_key or os.environ.get("GEMINI_API_KEY")
            if not key:
                raise ProviderError(FailureKind.AUTH, "GEMINI_API_KEY is not set")
            self._client = genai.Client(api_key=key)
        return self._client

    async def generate(self, model: str, req: ModelRequest) -> ProviderResult:
        from google.genai import types as gt  # lazy
        cfg = gt.GenerateContentConfig(
            system_instruction=req.system or None,
            temperature=req.temperature,
            seed=req.seed,
            max_output_tokens=req.max_output_tokens,
            response_mime_type="application/json" if req.schema else None,
            response_json_schema=req.schema,
        )
        contents = [gt.Content(role="model" if m["role"] == "assistant" else "user",
                               parts=[gt.Part(text=m["content"])]) for m in req.messages]
        try:
            resp = await asyncio.wait_for(
                self._c().aio.models.generate_content(model=model, contents=contents, config=cfg), req.timeout_s)
        except ProviderError:
            raise
        except BaseException as exc:  # noqa: BLE001 - classify everything the SDK raises
            raise classify(exc) from exc
        fb = getattr(resp, "prompt_feedback", None)
        if fb is not None and getattr(fb, "block_reason", None):
            raise ProviderError(FailureKind.SAFETY_BLOCK, f"prompt blocked: {fb.block_reason}")
        cands = getattr(resp, "candidates", None) or []
        if cands and str(getattr(cands[0], "finish_reason", "")).upper().endswith("SAFETY"):
            raise ProviderError(FailureKind.SAFETY_BLOCK, "response blocked by safety filter")
        if cands and str(getattr(cands[0], "finish_reason", "")).upper().endswith("MAX_TOKENS"):
            raise ProviderError(FailureKind.INVALID_OUTPUT, "output truncated at max_output_tokens")
        usage = getattr(resp, "usage_metadata", None)
        return ProviderResult(text=resp.text or "",
                              tokens_in=getattr(usage, "prompt_token_count", 0) or 0,
                              tokens_out=getattr(usage, "candidates_token_count", 0) or 0)

    async def embed(self, model: str, texts: list[str]) -> EmbedResult:
        from google.genai import types as gt

        config = None
        contents: list[str] | list[gt.Content] = texts
        if model == "gemini-embedding-2":
            config = gt.EmbedContentConfig(output_dimensionality=768)
            contents = [gt.Content(role="user", parts=[gt.Part(text=text)]) for text in texts]
        try:
            resp = await asyncio.wait_for(
                self._c().aio.models.embed_content(model=model, contents=contents, config=config), timeout=5,
            )
        except Exception as exc:
            classified = exc if isinstance(exc, ProviderError) else classify(exc)
            raise ProviderError(classified.kind, "Gemini embedding request failed.", classified.retry_after_s) from None
        try:
            vectors = [list(embedding.values) for embedding in resp.embeddings]
        except (AttributeError, TypeError):
            raise ProviderError(FailureKind.INVALID_OUTPUT, "Gemini embedding output is invalid.") from None
        return EmbedResult(vectors=vectors, tokens_in=sum(len(text) for text in texts) // 4)

"""Secondary provider via LiteLLM (failover only, ADR-002). Which provider is decided at C-00;
the model string (e.g. "<provider>/<model>") comes from BEBSHAX_SECONDARY_*_MODEL.
LiteLLM is imported lazily. Not yet exercised against a live API.
"""
from __future__ import annotations

from dataclasses import dataclass

from ..types import EmbedResult, FailureKind, ModelRequest, ProviderError, ProviderResult
from .base import classify_common, kind_from_http

# LiteLLM exception class name -> kind. Matched by name so this module imports without LiteLLM.
_BY_NAME = {
    "RateLimitError": FailureKind.RATE_LIMIT,
    "Timeout": FailureKind.TIMEOUT,
    "APIConnectionError": FailureKind.SERVER,
    "ServiceUnavailableError": FailureKind.SERVER,
    "InternalServerError": FailureKind.SERVER,
    "AuthenticationError": FailureKind.AUTH,
    "PermissionDeniedError": FailureKind.AUTH,
    "ContextWindowExceededError": FailureKind.CONTEXT_LENGTH,
    "ContentPolicyViolationError": FailureKind.SAFETY_BLOCK,
    "BudgetExceededError": FailureKind.QUOTA,
}


def classify(exc: BaseException) -> ProviderError:
    common = classify_common(exc)
    if common:
        return common
    msg = str(exc)[:300]
    for cls in type(exc).__mro__:
        if cls.__name__ in _BY_NAME:
            kind = _BY_NAME[cls.__name__]
            if kind is FailureKind.RATE_LIMIT and "quota" in msg.lower():
                kind = FailureKind.QUOTA
            return ProviderError(kind, msg)
    return ProviderError(kind_from_http(getattr(exc, "status_code", None), msg), msg)


@dataclass
class LiteLLMProvider:
    name: str = "secondary"

    async def generate(self, model: str, req: ModelRequest) -> ProviderResult:
        import litellm  # lazy
        messages = ([{"role": "system", "content": req.system}] if req.system else []) + list(req.messages)
        kwargs = dict(model=model, messages=messages, temperature=req.temperature,
                      max_tokens=req.max_output_tokens, timeout=req.timeout_s)
        if req.seed is not None:
            kwargs["seed"] = req.seed
        if req.schema:
            kwargs["response_format"] = {"type": "json_schema",
                                         "json_schema": {"name": req.prompt_id.split("@")[0], "schema": req.schema}}
        try:
            resp = await litellm.acompletion(**kwargs)
        except BaseException as exc:  # noqa: BLE001
            raise classify(exc) from exc
        choice = resp.choices[0]
        if getattr(choice, "finish_reason", None) == "content_filter":
            raise ProviderError(FailureKind.SAFETY_BLOCK, "response blocked by content filter")
        usage = getattr(resp, "usage", None)
        return ProviderResult(text=choice.message.content or "",
                              tokens_in=getattr(usage, "prompt_tokens", 0) or 0,
                              tokens_out=getattr(usage, "completion_tokens", 0) or 0)

    async def embed(self, model: str, texts: list[str]) -> EmbedResult:
        import litellm  # lazy
        try:
            resp = await litellm.aembedding(model=model, input=texts)
        except BaseException as exc:  # noqa: BLE001
            raise classify(exc) from exc
        vecs = [d["embedding"] if isinstance(d, dict) else d.embedding for d in resp.data]
        return EmbedResult(vectors=vecs, tokens_in=getattr(getattr(resp, "usage", None), "prompt_tokens", 0) or 0)

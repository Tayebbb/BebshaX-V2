"""The 8 failure kinds, mapped from each adapter's error shapes (05 §8). No SDKs needed:
the classifiers read status codes, messages and class names."""
from __future__ import annotations

import asyncio

import pytest

from bebshax.llm import FailureKind as K
from bebshax.llm.providers import gemini, litellm_secondary, ollama


class GenaiAPIError(Exception):  # shape of google.genai.errors.APIError
    def __init__(self, code, status, message, details=None):
        super().__init__(message)
        self.code, self.status, self.message, self.details = code, status, message, details


QUOTA_MSG = "You exceeded your current quota, please check your plan and billing details."


def test_gemini_429_per_minute_is_rate_limit_with_retry_delay():
    details = [{"@type": "type.googleapis.com/google.rpc.QuotaFailure",
                "violations": [{"quotaId": "GenerateRequestsPerMinutePerProjectPerModel-FreeTier"}]},
               {"@type": "type.googleapis.com/google.rpc.RetryInfo", "retryDelay": "17s"}]
    err = gemini.classify(GenaiAPIError(429, "RESOURCE_EXHAUSTED", QUOTA_MSG, details))
    assert err.kind is K.RATE_LIMIT and err.retry_after_s == 17.0


def test_gemini_429_per_day_is_quota():
    details = [{"violations": [{"quotaId": "GenerateRequestsPerDayPerProjectPerModel-FreeTier"}]}]
    assert gemini.classify(GenaiAPIError(429, "RESOURCE_EXHAUSTED", QUOTA_MSG, details)).kind is K.QUOTA


@pytest.mark.parametrize("code,status,msg,kind", [
    (504, "DEADLINE_EXCEEDED", "Deadline expired", K.TIMEOUT),
    (500, "INTERNAL", "Internal error", K.SERVER),
    (503, "UNAVAILABLE", "The model is overloaded", K.SERVER),
    (401, "UNAUTHENTICATED", "API key not valid", K.AUTH),
    (403, "PERMISSION_DENIED", "Permission denied", K.AUTH),
    (400, "INVALID_ARGUMENT", "The input token count exceeds the maximum number of tokens allowed", K.CONTEXT_LENGTH),
])
def test_gemini_errors(code, status, msg, kind):
    assert gemini.classify(GenaiAPIError(code, status, msg)).kind is kind


def test_python_timeouts_and_connection_drops():
    for mod in (gemini, litellm_secondary, ollama):
        assert mod.classify(asyncio.TimeoutError()).kind is K.TIMEOUT
        assert mod.classify(ConnectionResetError("reset")).kind is K.SERVER


def _litellm(name, msg="", status=None):
    cls = type(name, (Exception,), {})
    e = cls(msg)
    e.status_code = status
    return e


@pytest.mark.parametrize("name,msg,kind", [
    ("RateLimitError", "slow down", K.RATE_LIMIT),
    ("RateLimitError", "You exceeded your current quota", K.QUOTA),
    ("Timeout", "", K.TIMEOUT),
    ("ServiceUnavailableError", "", K.SERVER),
    ("InternalServerError", "", K.SERVER),
    ("AuthenticationError", "", K.AUTH),
    ("ContextWindowExceededError", "", K.CONTEXT_LENGTH),
    ("ContentPolicyViolationError", "", K.SAFETY_BLOCK),
])
def test_litellm_errors(name, msg, kind):
    assert litellm_secondary.classify(_litellm(name, msg)).kind is kind


def test_litellm_subclass_matches_parent_name():
    parent = type("RateLimitError", (Exception,), {})
    child = type("ProviderSpecificRateLimit", (parent,), {})
    assert litellm_secondary.classify(child("x")).kind is K.RATE_LIMIT


class _Resp:
    def __init__(self, status, text):
        self.status_code, self.text = status, text


class HTTPStatusError(Exception):
    def __init__(self, status, text):
        super().__init__(f"HTTP {status}")
        self.response = _Resp(status, text)


@pytest.mark.parametrize("exc,kind", [
    (HTTPStatusError(500, "model runner crashed"), K.SERVER),
    (HTTPStatusError(400, "context length exceeded"), K.CONTEXT_LENGTH),
    (type("ReadTimeout", (Exception,), {})("t"), K.TIMEOUT),
    (type("ConnectError", (Exception,), {})("refused"), K.SERVER),
])
def test_ollama_errors(exc, kind):
    assert ollama.classify(exc).kind is kind


def test_all_eight_kinds_are_reachable():
    seen = {gemini.classify(GenaiAPIError(c, s, m)).kind for c, s, m in [
        (429, "", "PerDay quota"), (429, "", "rate limit"), (504, "", "deadline"), (500, "", ""),
        (401, "", ""), (400, "", "input token count exceeds the limit")]}
    seen.add(litellm_secondary.classify(_litellm("ContentPolicyViolationError")).kind)
    seen.add(K.INVALID_OUTPUT)  # produced by the gateway's schema check, see test_gateway
    assert seen == set(K)

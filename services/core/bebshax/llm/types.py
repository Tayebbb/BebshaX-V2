"""Shared types for the model gateway (05 §8)."""
from __future__ import annotations

import enum
from dataclasses import dataclass, field
from typing import Any, Awaitable, Callable, Literal


class Tier(str, enum.Enum):
    REASONING = "reasoning"  # Planner, Critic, Synthesizer
    FAST = "fast"            # Persona Respondent, Interviews, Evidence Analyst, Guard classifier
    EMBED = "embed"


class Mode(str, enum.Enum):
    LIVE = "LIVE"
    LOCAL = "LOCAL"    # Ollama; always degraded
    FAKE = "FAKE"      # fixtures; tests and CI
    REPLAY = "REPLAY"  # never calls models


class FailureKind(str, enum.Enum):
    """The 8 kinds kept from the legacy taxonomy (05 §8). Values match events.schema.json error_code."""
    RATE_LIMIT = "RATE_LIMIT"
    QUOTA = "QUOTA"
    TIMEOUT = "TIMEOUT"
    SERVER = "SERVER"
    AUTH = "AUTH"
    INVALID_OUTPUT = "INVALID_OUTPUT"
    SAFETY_BLOCK = "SAFETY_BLOCK"
    CONTEXT_LENGTH = "CONTEXT_LENGTH"


# Retry on the same provider for these.
RETRYABLE = {FailureKind.RATE_LIMIT, FailureKind.TIMEOUT, FailureKind.SERVER}
# Move to the next provider (if the run allows) for these, after retries.
FAILOVER_ON = {FailureKind.RATE_LIMIT, FailureKind.TIMEOUT, FailureKind.SERVER, FailureKind.QUOTA, FailureKind.AUTH}
# Count toward opening the circuit breaker.
BREAKER_COUNTS = {FailureKind.RATE_LIMIT, FailureKind.TIMEOUT, FailureKind.SERVER, FailureKind.QUOTA, FailureKind.AUTH}


Message = dict  # {"role": "user" | "assistant", "content": str}


@dataclass(frozen=True)
class ModelRequest:
    tier: Tier
    prompt_id: str                     # "planner@1": recorded on every model_call row
    messages: tuple[Message, ...]
    system: str = ""
    schema: dict | None = None         # JSON schema for native structured output
    temperature: float = 0.0
    seed: int | None = None
    max_output_tokens: int = 2048
    cache: bool = False                # only allowed at temperature 0, never for persona sampling (S2)
    step_key: str | None = None
    timeout_s: float = 60.0


@dataclass
class ProviderResult:
    text: str
    tokens_in: int
    tokens_out: int


@dataclass
class EmbedResult:
    vectors: list[list[float]]
    tokens_in: int


@dataclass
class ModelResult:
    data: Any                          # parsed JSON when a schema was given, else the text
    text: str
    provider: str
    model: str
    tokens_in: int
    tokens_out: int
    latency_ms: int
    cache_hit: bool
    degraded: bool
    repairs: int = 0


@dataclass
class CallRecord:
    """One row of model_call (06 §2). Written for every attempt, including failures and cache hits."""
    run_id: str
    step_key: str | None
    provider: str
    model: str
    prompt_id: str
    tokens_in: int
    tokens_out: int
    latency_ms: int
    status: Literal["ok", "error", "invalid_output"]
    failure_kind: FailureKind | None
    cache_hit: bool
    degraded: bool
    est_cost_micros: int | None


EventSink = Callable[[str, dict], Awaitable[None]]  # (event type, payload) -> None


async def _no_events(_type: str, _payload: dict) -> None:
    return None


@dataclass
class RunContext:
    """Gateway state for a leased Run or a Source operation without Run accounting."""
    run_id: str | None
    mode: Mode
    budget: "Budget"  # noqa: F821  (llm.budget.Budget)
    allow_failover: bool = True
    degraded: bool = False
    on_event: EventSink = field(default=_no_events)
    _degraded_announced: set = field(default_factory=set)


# ---------- errors ----------

class GatewayError(Exception):
    kind: FailureKind | None = None


class ProviderError(GatewayError):
    """Raised by adapters, already classified."""

    def __init__(self, kind: FailureKind, message: str = "", retry_after_s: float | None = None):
        super().__init__(f"{kind.value}: {message}")
        self.kind = kind
        self.retry_after_s = retry_after_s


class ProviderUnavailable(GatewayError):
    """Every allowed provider failed. The run ends FAILED_PROVIDER."""

    def __init__(self, kind: FailureKind, message: str):
        super().__init__(message)
        self.kind = kind


class InvalidOutput(GatewayError):
    """Schema validation still failed after the allowed repairs. The run ends FAILED_LLM_OUTPUT (or the node marks the item invalid)."""
    kind = FailureKind.INVALID_OUTPUT


class BudgetExceeded(GatewayError):
    """Raised before a call that would break the run budget (BR-10)."""

    def __init__(self, reason: Literal["calls", "tokens", "deadline"]):
        super().__init__(f"run budget exceeded: {reason}")
        self.reason = reason


class ReplayModeError(GatewayError):
    """REPLAY runs never call models (BR-12)."""

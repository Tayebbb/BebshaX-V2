"""Gateway configuration: tier routing, retry policy, breaker, cache, prices.

Model names and prices are NOT hard-coded: they are set per environment (C-00 decides the
secondary provider and the price table from the providers' pricing pages). Missing values make
LIVE calls fail at startup instead of silently using a guessed model.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field

from .types import Mode, Tier


@dataclass(frozen=True)
class Route:
    provider: str  # "gemini" | "secondary" | "ollama" | "fake"
    model: str


@dataclass(frozen=True)
class RetryPolicy:
    max_attempts: int = 3          # per provider, for RATE_LIMIT / TIMEOUT / SERVER
    base_delay_s: float = 0.5
    max_delay_s: float = 8.0


@dataclass(frozen=True)
class BreakerPolicy:
    failure_threshold: int = 5     # consecutive failures (05 §8)
    open_seconds: float = 60.0


@dataclass(frozen=True)
class Price:
    in_micros_per_mtok: int        # USD micros per 1M input tokens
    out_micros_per_mtok: int


@dataclass
class GatewayConfig:
    # Ordered routes per (mode, tier). The first is primary; later ones are failover targets.
    routes: dict[tuple[Mode, Tier], list[Route]] = field(default_factory=dict)
    retry: RetryPolicy = field(default_factory=RetryPolicy)
    breaker: BreakerPolicy = field(default_factory=BreakerPolicy)
    cache_ttl_s: float = 7 * 24 * 3600
    # Prompt ids that must never be cached, whatever the request says (S2: independent persona sampling).
    never_cache_prefixes: tuple[str, ...] = ("persona_respondent", "interview")
    prices: dict[str, Price] = field(default_factory=dict)  # by model name
    # Per-provider limits shared by every run in the worker, so a 24 x 2 panel cannot exceed a
    # free-tier quota or open hundreds of connections. Unset = unlimited.
    max_concurrent: dict[str, int] = field(default_factory=dict)  # calls in flight per provider
    rpm: dict[str, int] = field(default_factory=dict)             # requests per minute per provider

    def routes_for(self, mode: Mode, tier: Tier) -> list[Route]:
        r = self.routes.get((mode, tier))
        if not r:
            raise LookupError(f"no model configured for mode={mode.value} tier={tier.value}")
        return r

    def cost_micros(self, model: str, tokens_in: int, tokens_out: int) -> int | None:
        p = self.prices.get(model)
        if p is None:
            return None
        return (tokens_in * p.in_micros_per_mtok + tokens_out * p.out_micros_per_mtok) // 1_000_000


def from_env(env: dict[str, str] | None = None) -> GatewayConfig:
    """Build routes from environment variables. Unset variables leave that route out.

    BEBSHAX_GEMINI_{REASONING,FAST,EMBED}_MODEL      primary (LIVE)
    BEBSHAX_SECONDARY_{REASONING,FAST,EMBED}_MODEL   LiteLLM model string, failover (LIVE)
    BEBSHAX_OLLAMA_{REASONING,FAST,EMBED}_MODEL      LOCAL mode
    BEBSHAX_{GEMINI,SECONDARY,OLLAMA}_MAX_CONCURRENT calls in flight per provider
    BEBSHAX_{GEMINI,SECONDARY,OLLAMA}_RPM            requests per minute per provider
    """
    env = dict(os.environ if env is None else env)
    cfg = GatewayConfig()
    for tier in Tier:
        t = tier.value.upper()
        live = [Route(p, env[f"BEBSHAX_{k}_{t}_MODEL"])
                for p, k in (("gemini", "GEMINI"), ("secondary", "SECONDARY"))
                if env.get(f"BEBSHAX_{k}_{t}_MODEL")]
        if live:
            cfg.routes[(Mode.LIVE, tier)] = live
        if env.get(f"BEBSHAX_OLLAMA_{t}_MODEL"):
            cfg.routes[(Mode.LOCAL, tier)] = [Route("ollama", env[f"BEBSHAX_OLLAMA_{t}_MODEL"])]
        cfg.routes[(Mode.FAKE, tier)] = [Route("fake", f"fake-{tier.value}")]
    for provider in ("gemini", "secondary", "ollama"):
        for key, target in (("MAX_CONCURRENT", cfg.max_concurrent), ("RPM", cfg.rpm)):
            v = env.get(f"BEBSHAX_{provider.upper()}_{key}")
            if v:
                n = int(v)
                if n < 1:
                    raise ValueError(f"BEBSHAX_{provider.upper()}_{key} must be at least 1")
                target[provider] = n
    return cfg

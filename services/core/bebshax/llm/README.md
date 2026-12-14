# llm/ — model gateway (AI-02)

Owner: Samprity. Reviewer: Pantha. Spec: planning/05 §5, §7, §8.

Model generation uses `Gateway.generate(request, run_context)`. Embeddings use `Gateway.embed(texts, run_context)`.

```python
from bebshax.llm import Budget, Gateway, Mode, ModelRequest, RunContext, Tier, from_env
from bebshax.llm.providers.gemini import GeminiProvider
from bebshax.llm.providers.litellm_secondary import LiteLLMProvider
from bebshax.llm.providers.ollama import OllamaProvider
from bebshax.llm.providers.fake import FakeProvider

gw = Gateway(config=from_env(), providers={"gemini": GeminiProvider(), "secondary": LiteLLMProvider(),
                                           "ollama": OllamaProvider(), "fake": FakeProvider()},
             recorder=pg_model_call_recorder)          # writes model_call rows
ctx = RunContext(run_id=run.id, mode=Mode(run.mode), budget=Budget(max_calls=..., max_tokens=..., deadline_at=...),
                 allow_failover=True, on_event=write_run_event)
res = await gw.generate(ModelRequest(tier=Tier.REASONING, prompt_id="planner@1", system=..., messages=(...,),
                                     schema=RESEARCH_PLAN_SCHEMA, temperature=0, step_key="planner:v1"),
                        ctx, max_repairs=2)
res.data        # validated JSON
```

## What it guarantees

| Rule | Where |
|---|---|
| Tiers `reasoning` / `fast` / `embed`, routed per mode | `config.py` |
| LIVE: Gemini first, then the secondary only if `allow_failover`; using it sets `ctx.degraded` and emits `model.degraded` once (BR-11) | `gateway._with_failover` |
| LOCAL (Ollama) is always degraded; FAKE uses fixtures; REPLAY never calls a model | `gateway._routes` |
| RATE_LIMIT / TIMEOUT / SERVER retried with jittered backoff (honours Gemini `retryDelay`); QUOTA / AUTH fail over at once; SAFETY_BLOCK / CONTEXT_LENGTH raise | `types.py` sets, `_with_failover` |
| Circuit breaker per provider: 5 consecutive failures → open 60 s → one trial call | `breaker.py` |
| Budget checked before every call, counting calls in flight (no overshoot during fan-out); failed calls count | `budget.py` |
| Native JSON-schema output, validated; at most `max_repairs` re-prompts (Planner 2, others 1), then `InvalidOutput`. Never coerced | `gateway.generate` |
| Cache: temperature 0 only, never `persona_respondent*` / `interview*`, primary-route results only, 7-day TTL | `cache.py`, `_check_cache_rules` |
| One `CallRecord` per Run-scoped attempt or cache hit, including failures and invalid outputs | `_record` |
| Cost estimate only from a configured price table; unpriced → `None`, never guessed | `config.cost_micros` |

Evidence query embeddings use the calling Run's budget and recorder. Background Source Chunk indexing has no Run ID and uses its own per-batch gateway budget. Its outcome is tracked by the Source embedding job, and the gateway skips Run-level `model_call` records.

The 8 failure kinds: `RATE_LIMIT`, `QUOTA`, `TIMEOUT`, `SERVER`, `AUTH`, `INVALID_OUTPUT`, `SAFETY_BLOCK`, `CONTEXT_LENGTH`.

## Configuration

`from_env()` reads `BEBSHAX_{GEMINI,SECONDARY,OLLAMA}_{REASONING,FAST,EMBED}_MODEL`, plus `GEMINI_API_KEY`, `OLLAMA_HOST` and the secondary provider's own key variable. A missing model makes that route unavailable. Nothing defaults to a guessed model name.

## Tests

```
pip install -r bebshax/llm/requirements.txt
cd services/core && python -m pytest tests/unit/llm -q
```

Offline tests cover failover, budgets, Run-scoped recording, failure classification, and Gemini embedding request serialization through the SDK with a local mock transport.

## Not done yet

- **Live calls were not exercised.** The Gemini, LiteLLM and Ollama adapters are written against their documented APIs. The google-genai config fields and error attributes were checked against the installed SDK. No request has gone to a real endpoint. Needs a `GEMINI_API_KEY`, and Ollama on this machine.
- **The secondary provider is undecided** (C-00, Sazid). The adapter works with any LiteLLM model string.
- **Price table empty** until C-00 fills it from the pricing pages.
- **Postgres cache store:** `Cache` defines the persistence interface. The Run feature provides `PostgresRunCallRecorder` for the `model_call` table.
- **Events:** the gateway emits only `model.degraded`. Nodes emit `budget.updated` at node boundaries from `budget.snapshot()`, as the golden fixtures do.

# 05 — AI / ML Architecture

This document is the canonical reference for the agent graph, agent registry, persona machine learning, the simulation method, memory, model routing and AI safety.

- **Owners.** Graph, LLM nodes, gateway and tools: **Samprity**. Persona selector, statistics engine and evidence retrieval: **Pantha**.
- **Framework.** LangGraph 1.x `StateGraph` with `PostgresSaver` (ADR-001). `thread_id` = `run_id`.
- **Node design.** Every node is a pure async function `node(state_slice, deps) -> typed_output`. The functions live in `agents/nodes/` and are framework-agnostic, so the asyncio fallback only rewires them.

## 1. Typed research state

Working state is the LangGraph state, checkpointed per step. Durable product copies go to our Postgres tables. Persona fan-out uses `Send`, and the results are merged by a list reducer.

```text
ResearchState
  run_id, workspace_id, study: StudySnapshot, mode: LIVE|REPLAY, seed: int, lang: en|bn, persona_pack: usa|bn_in_proxy
  budget: Budget{max_calls, max_tokens, deadline_at, used_calls, used_tokens}
  plan: ResearchPlan | None            # hypotheses[], panel_spec, questions[], evidence_queries[], probes[]
  plan_approved: bool
  evidence: list[ClaimDraft]           # each with citation chunk_ids
  panel: PanelRef                      # persona_ids, selection_meta (scores, filters, abstentions)
  responses_ref: ResponseSetRef        # stored in DB; state keeps IDs/counters only (context hygiene)
  stats: PanelStats | None             # per scenario/question distributions, CIs, deltas
  robustness: list[RobustnessVerdict]
  interviews: list[InterviewRef]
  critique: Critique | None            # per-claim support status, contradictions, gaps
  replans_used: int (max 1)
  brief: BriefDraft | None
  status, failure: FailureInfo | None, degraded: bool
```

Large payloads (chunks, responses) are stored by ID. Nodes fetch them just in time, following the Anthropic context-engineering guidance.

## 2. Agent-state graph

```mermaid
stateDiagram-v2
  [*] --> Guard
  Guard --> Plan: policy ok (BR-5, BR-7)
  Guard --> Failed: FAILED_POLICY / FAILED_VALIDATION
  Plan --> AwaitApproval: plan schema-valid
  Plan --> Failed: FAILED_LLM_OUTPUT (after 2 repairs)
  AwaitApproval --> Cancelled: user cancels
  AwaitApproval --> Prepare: approved (interrupt resumed via Command)
  state Prepare <<fork>>
  Prepare --> Evidence
  Prepare --> SelectPanel
  Evidence --> Join
  SelectPanel --> PanelFanout: ≥ min personas
  SelectPanel --> Join: abstained (no matching personas)
  PanelFanout --> Join
  state Join <<join>>
  Join --> Stats
  Stats --> Robustness: P1 sensitivity enabled
  Stats --> Interviews: P1 probes present
  Stats --> Critic
  Robustness --> Critic
  Interviews --> Critic
  Critic --> Replan: coverage gap AND replans_used = 0 AND budget left
  Replan --> Evidence
  Critic --> Synthesize: verification done
  Synthesize --> PublishGate
  PublishGate --> Published: BR-2/3/6 satisfied
  PublishGate --> Failed: FAILED_INSUFFICIENT_DATA
  Published --> [*]
  note right of PanelFanout: parallel, semaphore-bounded, one fresh context per persona×scenario×variant
  note right of Failed: any node: BUDGET_EXCEEDED / CANCELLED checked between steps
```

### Global transitions

These apply to every node:
- Checking `cancel_requested` leads to `Cancelled`.
- Budget exhaustion leads to `BudgetExceeded`, with partial artifacts kept and no brief.
- An unrecoverable provider error after failover leads to `FAILED_PROVIDER`.

### Termination guarantees

- The graph is a DAG plus exactly one bounded back-edge (Replan, max 1).
- Every LLM node has its own maximum attempts.
- The run has a wall-clock deadline.

## 3. Agent / node registry

Five LLM roles, the rest deterministic (02 §6).

| Node | Kind | Responsibility | Inputs → Outputs | Tools / state access | Model tier | Termination & failure | Eval | Owner |
|---|---|---|---|---|---|---|---|---|
| Guard | function | BR-5/BR-7 policy, input sanitation, budget init | StudySnapshot → ok/FailureInfo | read study | none (+ `fast` classifier for BR-7 ambiguous cases) | Fail closed on classifier error | Policy suite (E1, E11–E13) | Samprity |
| **Planner** | LLM | Hypotheses, panel spec, questions with response schema, evidence queries, probes, cost estimate | Study → `ResearchPlan` | none (no tools) | `reasoning` | Schema validation; 2 repair attempts; then FAILED_LLM_OUTPUT | Plan-quality rubric (08 §3) | Samprity |
| AwaitApproval | HITL `interrupt()` | Checkpoint and suspend until the user approves or edits; the API resumes it with `Command(resume=approved_plan)`. Code before `interrupt()` must be idempotent, because the node re-executes on resume. | plan → approved plan | — | none | Timeout 24 h → CANCELLED | E2E | Samprity |
| **Evidence Analyst** | LLM + tools | Extract atomic claims from retrieved chunks, each with chunk citations | queries → `ClaimDraft[]` | `search_evidence` (read, run-scoped), `fetch_url`¹ (P1) | `fast` | Max 6 tool calls; claims without citation dropped | Citation accuracy (08 §3) | Samprity |
| SelectPanel | function | Persona selection (§4) | panel_spec → PanelRef | `select_personas` | none | Abstain if < `min_personas`; record reasons | Selector eval (08 §2) | Pantha |
| **Persona Respondent** (fan-out) | LLM | Answer the plan's questions *as* one persona, in a fresh context, structured | persona card + scenario + question variant → `PanelResponse` | none | `fast` | 1 repair; then response marked INVALID (counted, not padded) | Fidelity and consistency (08 §3) | Samprity |
| Stats | function | Distributions, bootstrap CIs, scenario deltas, diversity metrics | responses → `PanelStats` | `compute_stats` | none | Deterministic | Unit and property tests | Pantha |
| Robustness (P1) | function + fan-out reuse | Perturbation sweep; verdict STABLE/FRAGILE/INCONCLUSIVE | stats per variant → verdicts | `compute_robustness` | none (reuses Respondent) | Skipped if budget < sweep cost (explicit event) | Sensitivity tests | Pantha (verdict logic, ML-05). The variant fan-out reuses Samprity's PanelFanout node (AI-09). |
| Interviews (P1) | LLM | Follow-up probes with identity card + drift check | persona + probe → transcript | `persona_memory` (read/write own persona only) | `fast` | Max 4 turns per probe | Drift and contradiction detection | Samprity |
| **Critic / Verifier** | LLM + function | Resolve citations (deterministic), entailment check (LLM), contradiction scan, coverage gaps | claims + stats → `Critique` | `resolve_citation`, `search_evidence` | `reasoning` | Unparseable output → all affected claims marked UNSUPPORTED (fail safe) | Fabricated-claim rate; judge agreement | Samprity |
| Replan | function | Turn gaps into ≤ 3 extra queries / ≤ 1 extra question | Critique → plan delta | — | none | Max 1 | Termination test | Samprity |
| **Synthesizer** | LLM | Brief: claims by type, scenario comparison text, assumptions, validation plan | verified claims + stats → `BriefDraft` | none | `reasoning` | May only reference claim IDs that exist; unknown IDs → rejected | Brief rubric | Samprity |
| PublishGate | function | Enforce BR-2/3/4/6; strip ungrounded sections (L17-4) | BriefDraft → Brief | write brief | none | FAILED_INSUFFICIENT_DATA | Golden E2–E4 | Pantha |

¹ `fetch_url` is restricted to user-approved domains in the plan. SSRF protections are in 07 §6.

### Tool registry

`tools/registry.py`, owned by Samprity. Implementations are owned by the module owners.

Each tool declares:
- a Pydantic input/output schema;
- a permission (`read_run`, `write_run`, `network`);
- a timeout;
- an idempotency flag.

Tools are scoped to `(workspace_id, run_id)` by injected context and never by LLM-supplied arguments. No tool has side effects outside the run. The only external side effect is `fetch_url` (a GET to an approved domain).

### MCP server (P1, AI-13, Samprity; ADR-007)

`bebshax.mcp` exposes three **read-only** registry tools to external MCP clients:
- `search_evidence(study_id, query, k)`;
- `get_brief(brief_id)`, which returns the brief with its SYNTHETIC/EVIDENCE labels intact;
- `select_personas(panel_spec)`, which returns cards with provenance and the region label.

It uses the official `mcp` SDK, with stdio for local use and streamable HTTP mounted under `/mcp` on the API with the same Firebase token and workspace scoping. It provides no run or write tools and no cross-workspace access. Tests: the contract tests reuse the registry schemas, and the IDOR suite covers `/mcp`.

## 4. Persona ML (owner Pantha)

### Data

- **Source.** Nemotron-Personas-USA (CC-BY-4.0), pinned revision `5b4cd35a` (D L8).
- **Second pack (P0 for the demo, ML-06; ADR-013).** "Bengali-speaking India (proxy)": `nvidia/Nemotron-Personas-India` (CC-BY-4.0, V), revision `adefeefcc0fc3f85726d20bed0e4ed8d66372a54`, en_IN split. It is filtered to `state = West Bengal` OR `first_language = Bengali` and built with the same pipeline. Its manifest carries `region_label = "Regional proxy — Bengali-speaking India, not Bangladesh"`, and the label is copied onto every panel, card and brief. The pack is capped at about 50k rows for size.
- **P2.** Additional regional Nemotron sets (R: HF collection, CC-BY-4.0).
- **Pipeline.** Re-implemented from the legacy spec (M1): normalize → dedupe → identity-disjoint seeded split (seed 42) → build index.
- **Output.** A **persona pack**: Parquet of persona cards plus the index plus `manifest.json`, which records:
  - dataset revision;
  - code git SHA;
  - config hash;
  - library versions;
  - row counts;
  - eval metrics.
- **Storage.** The pack is built by CI (`make persona-pack`) and uploaded to object storage. The API verifies the manifest hash at startup. This fixes M3/L11.

### Persona card fields

- Each field carries provenance: `OBSERVED` (dataset), `INFERRED` (deterministic derivation such as an age band), or `SYNTHETIC` (narrative text from the dataset's synthetic generator).
- No income or OCEAN fields (M11).
- Hard validation of age 18–95 and occupation/age plausibility rules (M5).

### Selector (default)

1. **Hard facet filter** on region, age band and occupation keywords.
2. **Lexical scoring**: BM25 (`bm25s` or `rank-bm25`) and TF-IDF cosine, fused by RRF.
3. **MMR diversity re-rank** (λ chosen on the validation split).
4. **Seeded temperature sampling** without replacement.
5. **Abstention** if fewer than `min_personas` have a nonzero score (no padding, M2).

### Baselines and ablations (08 §2)

- random;
- occupation-frequency;
- TF-IDF;
- BM25;
- TF-IDF+NMF (legacy);
- optional dense embedding (Gemini embed or a small open model, offline).

### New relevance evaluation

The legacy identity-retrieval metric is not business relevance (01 §2). The new evaluation set is 120 (study brief → facet/relevance judgement) items, including 10 Bangla or Banglish briefs for the proxy pack:
- Graded by 2 team members using a rubric.
- 40 items double-labelled to compute Cohen's κ.
- Metrics: nDCG@k and diversity (intra-list attribute entropy).
- The selector is chosen on validation and reported once on test.

## 5. LLM nodes: prompting and structured output

- **Prompts.** Versioned files in `agents/prompts/*.md`, each with a front-matter `prompt_id@version`. The version is recorded in every `model_calls` row.
- **Structured output.** Native JSON-schema output for every LLM node. Validation happens with Pydantic. On failure there is at most one repair re-prompt (Planner gets two), then an explicit failure (legacy L17-10: never coerce).
- **Untrusted content** goes in a delimited `<untrusted_source id=…>` block with an instruction hierarchy note. Nodes that read untrusted text have **no write tools** (the Evidence Analyst can only search). This is a dual-LLM-style separation: the Synthesizer sees verified claim objects, not raw web text.
- **No hidden reasoning is surfaced.** Events carry structured summaries such as "Extracted 7 claims from 3 sources", not chain-of-thought.
- **Language.** Prompts are written in English. User-facing text fields (`brief`, persona open answers, interview turns) are generated in `state.lang`; enum and Likert answers stay language-neutral, so the statistics are identical across languages. Labels (SIMULATION, proxy region) are UI constants from the i18n catalog and are never LLM-generated, so they cannot be dropped or mistranslated.

## 6. Synthetic panel method (F2), safeguards S1–S7

| ID | Safeguard | Mechanism |
|---|---|---|
| S1 | Grounding | Personas come only from the dataset pack, and each response prompt includes the persona card with field provenance. User-provided customer notes (P2) are tagged OBSERVED. |
| S2 | Independent sampling | One model call per persona × scenario × variant, in a fresh context with no other personas' answers. Seed and temperature are recorded. |
| S3 | Distributions, not anecdotes | Likert and choice items are aggregated, with a bootstrap 95% CI (B = 2,000, seeded). The scenario delta CI comes from a paired bootstrap over personas. Open-text answers are summarized only with counts and quoted examples linked to response IDs. |
| S4 | Sensitivity | Variants: (a) paraphrased question (generated once at plan time and stored), (b) reversed option order, (c) alternate model tier. **STABLE** = sign of delta is consistent across all variants and the CI excludes 0 in the base; **FRAGILE** = sign flips in any variant; **INCONCLUSIVE** = otherwise. |
| S5 | Diversity / flattening | Normalized entropy of choice distributions; mean pairwise embedding distance of open answers; warning if below the threshold set during EV-02 calibration. |
| S6 | Labelling | Every artifact carries `SYNTHETIC` (BR-1). Statistics are worded as "in this simulated panel", never as market share or WTP (BR-4). |
| S7 | Claim linkage + contradiction | SYNTHETIC claims cite `panel_stat` or response IDs; the Critic checks that the cited numbers match `PanelStats` exactly (deterministic). |

**Reproducibility.**
- Statistics are deterministic given the stored responses and the seed (NFR-4).
- LLM sampling is not guaranteed reproducible across providers. Recorded responses make the replay exact, and live re-runs are compared via distribution overlap (08 §3).

**Limitations, stated in the brief.**
- Panels reflect model priors and dataset coverage (USA, or Bengali-speaking India as a proxy).
- They are not representative samples.
- They cannot estimate demand or WTP.

## 7. Memory

| Store | Scope | Contents | Lifecycle |
|---|---|---|---|
| Run working state | run | LangGraph checkpoints (`PostgresSaver`, own schema; IDs and counters only) | Deleted 7 days after terminal state |
| Evidence store | workspace + study | `sources`, `source_chunks` (FTS tsvector + pgvector embedding) | Retained with the study; purge on delete (NFR-8) |
| Persona interview memory | run + persona | Turn history + identity card. Retrieval score = 0.6·cos + 0.25·recency + 0.15·importance (formula retained from A5; recency half-life tuned per session length) | With the run |
| Prompt/response cache | global, keyed by hash(model, prompt_id@ver, inputs) | Only deterministic-temperature calls (Planner paraphrases, Critic) | 7 days; never caches persona sampling (that would break S2) |

There is no cross-workspace memory. Persona memory is never shared between runs.

## 8. Model gateway and routing (owner Samprity)

| Task | Tier | Notes |
|---|---|---|
| Planner, Critic, Synthesizer | `reasoning` | Few calls per run; quality-critical |
| Persona Respondent, Interviews, Evidence Analyst, Guard classifier | `fast` | High volume; free-eligible tier preferred |
| Embeddings | `embed` | Batched |

The gateway handles:
- **Provider adapters.** A Gemini adapter using the official `google-genai` SDK, a LiteLLM adapter for one secondary provider, and an Ollama adapter for the local open-weight `fast` tier (ADR-002).
- **Failover.** Retry with backoff on 429/5xx within the same provider, then failover to the secondary *only if the run policy allows*. Failover sets `degraded` (BR-11).
- **Circuit breaker.** Opens after 5 consecutive failures for 60 s.
- **Budget accounting.** Checked before each call, which can raise `BudgetExceeded`.
- **Token and cost estimation** per call, using a provider price table in config. Prices are entered from the pricing pages at C-00; they are not invented.
- **Caching** (§7).
- **`model_calls` record** for every call: provider, model, prompt_id@ver, tokens, latency, status, failure kind, run/step IDs, cache hit, degraded.

The legacy failure taxonomy is retained, slimmed to 8 kinds:

`RATE_LIMIT`, `QUOTA`, `TIMEOUT`, `SERVER`, `AUTH`, `INVALID_OUTPUT`, `SAFETY_BLOCK`, `CONTEXT_LENGTH`

### Modes

- `LIVE`.
- `LOCAL`: Ollama open-weight model. Used for development and CI evals, and as the venue-outage fallback (07 §5). Runs are labelled `degraded`.
- `FAKE`: deterministic fixtures for tests and CI.
- `REPLAY`: re-emits recorded events and artifacts. It never calls models and is always badged.

## 9. Human approval and uncertainty

- **HITL gate.** Plan approval is required before any fan-out spend. This is the "forecast before action" pattern: the plan shows the estimated calls and tokens.
- **Confidence-gated output (DocSync pattern).** Claims with PARTIAL support, and FRAGILE findings, are shown under "Needs real-world validation", each with a generated test (survey question, landing-page A/B, 5 customer interviews).

## 10. Agent observability

- An OTel span per node and per model call, with attributes `run_id`, `step_key`, `node`, `prompt_id`, `tokens` and `latency`.
- Exported to Cloud Trace (ADR-009).
- Product-facing events are written to `run_events` (06 §5).
- The per-run agent performance summary includes calls, tokens, latency per node, failures, replans and cost estimate. It appears in the run view and the eval reports.

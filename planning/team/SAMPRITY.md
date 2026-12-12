# Samprity — Agent Orchestration, Model Gateway & AI Quality

**You own:**
- `services/core/bebshax/agents/**`, `llm/**` and `tools/registry.py`.
- `contracts/events.schema.json`, `contracts/agent/**` and `contracts/fixtures/**`.
- `services/core/bebshax/mcp/**`.
- `evals/**`, except `evals/selector/` and `evals/retrieval/`.

**Tasks (09 §1):** C-02, SUB-02, AI-01…AI-09, AI-11, AI-13, EV-02, EV-03, DM-03. That is about 107 h. AI-10 (interviews) and AI-12 (web search) are unscheduled stretch tasks: start them only if M3 closes before 22 Dec.

**Fixed dates:** 14 Dec 23:59 BD submission video and dossier (you own SUB-02 and review SUB-01 AI claims); 22 Dec freeze; 26 Dec Congress Day.

**Added (10 §11):** AX-AI-04, 4 h, cross-model robustness comparison report (P2, only after AI-09 and EV-02 pass; cut first if M2 slips).

**AI-04 status:** Automated LIVE PASS. Independent human plan-quality review and Pantha’s review are pending. See the [status and routing proposal](../../evals/ai04/status.md) and [human review worksheet](../../evals/ai04/human-review.md).

## What you build

The LangGraph 1.x `StateGraph` (ADR-001; 05 §2–§3), checkpointed by `PostgresSaver` with `thread_id` = `run_id`. HITL uses `interrupt()` + `Command(resume=…)`; fan-out uses `Send`. Nodes:
- Guard
- Planner
- AwaitApproval (HITL)
- Evidence Analyst
- SelectPanel wiring
- Persona Respondent fan-out
- Stats/robustness wiring
- Critic/Verifier
- Replan (≤ 1)
- Synthesizer, writing in the study `lang` (en/bn). Safety labels come from the i18n catalog, never the LLM (ADR-013).
- Interviews (stretch)

You also build:
- the **model gateway** (05 §8): tiers, Gemini plus one secondary provider, Ollama (LOCAL: dev, CI evals, venue fallback; labelled degraded), FAKE mode, budgets, cache, the circuit breaker and `model_call` accounting;
- the read-only **MCP server** (AI-13, ADR-007): `search_evidence`, `get_brief`, `select_personas` over stdio + `/mcp`.

Then you prove the system works with the AI evals and the ablation (08 §3, §5).

You also own **SUB-02**, the ≤181-second submission video due 14 Dec. Coordinate with Tayeb for FE-01 mock screens; show only what runs, caption mock-data screens and designs honestly, and obtain Sazid's sign-off before upload.

## Inputs

- Tool implementations from Pantha, behind the signatures you fix in C-02 (06 §6):

| Tool | Pantha's task |
|---|---|
| `select_personas` | ML-02 |
| `compute_stats` | ML-04 |
| `compute_robustness` | ML-05 |
| `search_evidence` | BE-06 |
| `resolve_citation` | BE-07 |

  Until they land, use FAKE stubs.
- Run lifecycle hooks from Pantha (BE-04: state transitions, event writer from BE-05).
- Job runner from Sazid (INF-05). Your workflow executes inside a leased job, and each node is idempotent by `step_key` (04 §5).

## Rules you must enforce

- Only 5 LLM roles. Everything else is a deterministic function (02 §6).
- Use native JSON-schema output with at most one repair, then an explicit failure. Never coerce (L17-10).
- Untrusted content stays delimited, and nodes that read it get no write tools (05 §5, 07 §6).
- Independent persona sampling: a fresh context per call, and persona sampling is never cached (05 S2, §7).
- `interrupt()` re-executes the node from its start on resume, so everything before the interrupt must be idempotent (05 AwaitApproval).
- Failover sets `degraded`. Degraded runs are excluded from evals (08 §1).
- Events carry user-facing summaries, never chain-of-thought.

## Outputs and acceptance

- **11 Dec (M0):** spike verdict (AI-01), C-02 merged.
- **14 Dec (M1):** SUB-02 video is uploaded; every AI claim in SUB-01 maps to code or is marked "planned" (BR-16).
- **~18 Dec (M2):** a LIVE Bangla run on the proxy pack; G1–G8 produce briefs; E10–E13 and E15 pass.
- **22 Dec (freeze):** the eval report has N and CIs for every metric; the ablation decision rule is applied; MCP passes the EV-07 scoping test.
- **DM-03:** the write-up contains only measured numbers, each with its commit SHA.

## Do not touch

- `api/`, `domain/`, `data/`, `evidence/`, `ml/` (Pantha).
- `jobs/`, `demo/`, `obs/`, `infra/`, `e2e/` (Sazid).
- `apps/web` (Tayeb).
- `openapi.yaml`, where you are a required reviewer only.

## Partners

| Partner | Topic |
|---|---|
| Pantha | Tool signatures, PublishGate, stats, selector labels (you are the second labeller for ML-03, ~3 h) |
| Tayeb | Event and fixture shape |
| Sazid | Spike review, tracing, chaos, eval harness, submission claims review, Ollama model on the venue laptop |

## First three tasks

1. C-02: event and agent schemas plus fixtures. This unblocks Tayeb and SUB-02.
2. SUB-02: script and record the ≤181-second video by 14 Dec, using FE-01 mock screens provided by Tayeb; Sazid signs off before upload.
3. AI-01: LangGraph spike, ≤ 4 h: `Send` fan-out over 24 items, plus interrupt/resume across a worker restart with no duplicated side effects. If it fails, use the thin custom asyncio state machine (ADR-001 fallback). Then AI-02: gateway.

# BebshaX V2 — Team Brief (5-minute read)

## The competition (verified, 02 §1)

**CloudCamp Bangladesh — International AI Builders Congress.**
- **Finalist edits close 14 Dec 23:59 BD.**
- **Congress Day is 26 Dec** at DIU Ashulia (live demo + pitch).
- Rubric (100 pts): Innovation 20 · Technical Execution 20 · Business Model + Global Readiness 20 · Real-World Impact + Ethical AI 20 · Scalability + NRB Collaboration 10 · Presentation 10.
- **Fake demos or simulated claims presented as real performance lead to disqualification**, so we claim only what runs.
- Bangla/localization is expected. Our track is **CommerceSphere AI** (ADR-014).

## What we are building

**BebshaX is a verifiable synthetic-research copilot for Bangladeshi founders.** You give it a business decision ("subscription or pay-per-meal in Dhaka?"), 1–3 scenarios and a few sources, in Bangla or English. An agent workflow then:
1. Plans the study; you approve or edit the plan.
2. Pulls evidence with exact citations.
3. Asks a panel of dataset-grounded synthetic personas, each independently.
4. Computes intervals and stress-tests every finding.
5. Publishes a **decision brief in which every claim is typed (EVIDENCE / SYNTHETIC / ASSUMPTION) and verified**.

Personas are always labelled as simulations. No Bangladesh persona dataset exists, so the default pack is **Bengali-speaking India, labelled as a proxy** (ADR-013). Every brief ends with a plan to validate the result with real people.

## Why rebuild instead of refactor

The legacy code (audit: 01) buries real knowledge in sprawl:
- duplicate persona packages, slow unofficial LLM aggregators and custom auth;
- a shipped NMF model that **loses to plain TF-IDF (MRR 0.43 vs 0.75)**;
- evaluations that "passed" with zero findings.

**We keep (as specs, not code):** the Nemotron-Personas pipeline (pinned, CC-BY), the lexical selector with MMR and abstention, job/idempotency semantics, IDOR tests, the provider failure taxonomy, **12 regression edge cases** and 8 golden studies.

## Architecture

The system is a **modular monolith**: one Python codebase with two Cloud Run processes, `api` (FastAPI) and `worker`, on **Postgres + pgvector**. Postgres holds the data, the job queue, the event log and the hybrid evidence search.

The worker runs a **LangGraph 1.x StateGraph**, checkpointed by PostgresSaver:
- `interrupt()` provides plan approval;
- `Send` fans out the persona panel.

The graph is mostly deterministic, with **5 LLM roles** (Planner, Evidence Analyst, Persona Respondent, Critic, Synthesizer), a publish gate, one bounded replan and SSE progress.

Models: Gemini primary behind our gateway; one secondary for badged failover; **Ollama** for dev, CI evals and the venue-outage fallback; FAKE/REPLAY always badged.

A read-only **MCP server** exposes our tools. The React SPA runs on Firebase Hosting with Firebase Auth. There is no Redis and no Kubernetes. Details: 04, 05, 07.

## Three flagship innovations (03 §4)

1. **Verified Decision Brief:** a claim ledger with citations, a Critic, and a publish gate that downgrades unsupported claims.
2. **Synthetic Panel Robustness Lab:** independent sampling, bootstrap intervals and perturbation sweeps give each finding a **STABLE / FRAGILE / INCONCLUSIVE** verdict. It tells you when *not* to trust the simulation.
3. **Steerable Live Research Run:** an editable plan, approval before spend, a live agent graph, cancel/resume, and honest badges.

**The demo moment:** a Bangla study, 24 independent proxy personas × 2 scenarios, reproducible statistics, and a claim visibly refused publication because its citation does not resolve.

## Stack (ADR-001…014 in 02)

- **Backend and AI:** Python 3.12, FastAPI, LangGraph 1.x + langgraph-checkpoint-postgres, Gemini API, LiteLLM (secondary only), Ollama, MCP SDK.
- **Data:** Postgres 16 + pgvector (Neon or Cloud SQL).
- **Frontend:** React 19 + Vite + TypeScript + TanStack + Tailwind/shadcn + React Flow + MSW, with Bangla i18n.
- **Platform:** Firebase Auth/Hosting, Cloud Run, OpenTelemetry.

## Who owns what (≈ 410 h total, 09 §1)

| Person | Owns | Tasks |
|---|---|---|
| **Tayeb** | Entire web app, Bangla i18n, run, plan, brief, evidence and robustness views; frontend cleanup, optimization and performance check; business validation conversations | BIZ-01, FE-01…08/10/11/12/13, DM-02 (~91 h) |
| **Samprity** | LangGraph workflow and LLM nodes, model gateway, MCP server, event/agent schemas, AI evals and ablation, method page, **submission video** | C-02, SUB-02, AI-01…09/11/13, EV-02/03, DM-03 (~107 h) |
| **Pantha** | OpenAPI, database, auth/IDOR, run state machine and SSE, evidence store and retrieval eval, both persona packs, selector eval, statistics and robustness, publish gate | C-01, BE-01…07, ML-01…07 (~108 h) |
| **Sazid** | Day-0 confirmation, **submission dossier**, repo/CI/env, job queue, staging/prod, observability, E2E/eval harness, edge suite, REPLAY, chaos/security, **venue fallback laptop**, rehearsals | C-00, SUB-01, INF-01…11, EV-01/04–07, DM-01 (~104 h) |

One owner and one reviewer per task; you test your own work, Sazid verifies across the system. Interviews and web search are stretch. Personal briefs: `team/`.

## How we work: contracts first

Pantha owns `openapi.yaml`, Samprity the event/agent schemas; Tayeb builds on generated MSW mocks; CI fails on contract drift (06 §7).

## First moves (10–11 Dec)

| Person | First tasks |
|---|---|
| Sazid | **C-00:** confirm shortlist status, track, demo slot length, venue network and Prompt Challenge with organizers. Then repo, CI, `make up`. Start the SUB-01 dossier. |
| Pantha | C-01 OpenAPI → BE-01 schema; ML-01/ML-06 persona packs in parallel |
| Samprity | C-02 schemas and fixtures; AI-01 LangGraph spike (≤ 4 h, go/no-go); AI-02 gateway |
| Tayeb | FE-01 on mocks; book founder conversations |
| Samprity | C-02, then script and record the SUB-02 video using FE-01 screens provided by Tayeb |

## Milestones (09 §3)

| Date | Gate |
|---|---|
| 11 Dec | Contracts merged, spike verdict |
| **14 Dec 23:59** | Submission filed: video ≤ 181 s, every claim "implemented" or "planned" |
| ~18 Dec | Bangla study runs LIVE end to end on staging |
| ~21 Dec | Edge suites, REPLAY, security, robustness, MCP |
| **22 Dec** | Feature freeze; eval gates evaluated |
| 23–25 Dec | ≥ 20 rehearsals at ≥ 95% success; laptop fallback drilled |
| **26 Dec** | Congress Day |

**Critical path (~68 h):** C-00 → OpenAPI → DB → evidence store → Evidence Analyst → Critic → Synthesizer → latency test → demo.

If time runs short, cut in the order given in 09 §6. **Never cut** the verifier, publish gate, simulation and proxy labels, Bangla UI, REPLAY badge, security tests, submission or venue fallback.

## Biggest risks (02 §7)

1. Synthetic results presented as real demand → disqualification risk: labels, intervals, claims review (BR-16).
2. 16 days for ~410 h: daily burn-down, cut order, freeze on 22 Dec.
3. Venue network or provider outage: Ollama laptop and badged REPLAY.
4. Proxy personas misread as Bangladeshi: a visible proxy banner.
5. Unknown Gemini quotas: budgets, caching, LOCAL evals.

**All metric values in these documents are targets, not results.** Claim only what `evals/reports` measured.

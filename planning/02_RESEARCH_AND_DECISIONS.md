# 02 — Research & Architecture Decisions

Labels: **V** = VERIFIED from a primary page this session, **R** = REPORTED (secondary source or snippet), **U** = UNVERIFIED. Research date: Dec 2026. This file is canonical for the research evidence, the rubric and all ADRs.

## 1. Target hackathon & rubric

**Target: International AI Builders Congress 2026 (CloudCamp Bangladesh)**, `cloudcampbd.com/ai-builders-congress`. Everything below is **V**: read on 10 Dec 2026 from the event's public configuration, policy documents and rubric (the same public, read-only data the event page loads). An earlier assumption that the target was the Google Cloud Devpost has been **withdrawn**.

### 1.1 Dates (Asia/Dhaka)

| Milestone | Date | Status on 10 Dec |
|---|---|---|
| "Idea to Unicorn" preliminary submission | 1 Jul – 21 Nov, 08:00 | Closed |
| "Zero to Launch" preliminary submission | 20 Nov – 30 Nov, 23:59 | Closed |
| **Finalist edit window** (submission fields editable; 3–5 physical members) | 1 Dec – **14 Dec, 23:59** | Open; **4 days left** |
| **Congress Day** (in person, Daffodil International University, Ashulia, Dhaka) | **26 Dec, 07:00–20:00** | 16 days away |

An "event day" setting of 16 Dec exists but is unpublished. Treat it as **U** and confirm with the secretariat.

### 1.2 Official judging rubric (100 points, at least 5 judges)

| Criterion | Pts | What the judges look for (paraphrased from the published bands) |
|---|---|---|
| Innovation | 20 | Non-obvious, systems-level AI use. 16–20 = "breakthrough or globally competitive". |
| Technical Execution | 20 | Input → processing → output clarity, model-selection logic, AI integration depth, reliability, **explainability of the intelligence core**. 16–20 = production-grade maturity. |
| Business Model + Global Readiness | 20 | Value proposition, monetization, adoption pathway, cross-border viability, **evidence of market validation**. |
| Real-World Impact + Ethical AI | 20 | Problem significance, **measurable KPIs**, national relevance, responsible data, bias mitigation, transparency. |
| Scalability + NRB Collaboration | 10 | Cloud readiness, modular architecture, **NRB/global collaboration**, international standards. |
| Presentation | 10 | Storytelling, demo effectiveness, **ability to explain AI decisions**, investor readiness. |

### 1.3 Binding rules that shape this plan

| Rule (policy document) | Consequence for V2 |
|---|---|
| Fabricated results, fake demos or "simulated claims as real system performance" lead to disqualification (AI Usage 6; Eligibility 8; Prize 6) | BR-1, BR-4 and BR-12 become **compliance requirements**, not just good practice. REPLAY must never be presented as live. |
| Every submission needs a **Bangla or localization consideration** (Submission 4) | New ADR-013 and FR-24 (P0). |
| Teams pick one official challenge domain; custom ideas may be showcase-only (Eligibility 4–5) | New ADR-014: track selection. |
| Teams of 3–5 (Team 1). Our team has 4. NRB or international collaborators are encouraged and must be documented (Team 7–8). | An NRB advisor would add rubric points (A-7). This is a team decision, not engineering. |
| AI tools, prompts, data sources and external help must be documented (AI Usage 3–4, 12; Submission 8) | DM-03 write-up and the submission dossier SUB-01. |
| Personal or sensitive data must be anonymized; extra caution is required in Health, Fin and InfoTech (AI Usage 7–10) | Already covered by BR-7, NFR-8 and 07 §6. |
| Participants keep their IP; open-sourcing is optional (Terms 5, 8) | The repository can be public or private. A GitHub link earns pre-judging points (1.4). |
| Prizes: winner BDT 50,000, runner-up BDT 30,000, plus 5 × BDT 10,000 "Prompt Challenge" awards (Prize 3) | Prompt Challenge details are **U**. Ask the organizers. |

The preliminary-submission rules list the video contents: problem and users, AI solution, demo or walkthrough, AI approach (models, tools, RAG, data, workflow), impact, KPIs and next steps.

### 1.4 Submission form and automated pre-judging (V)

**Required fields:**
- project name;
- elevator pitch;
- public summary;
- problem statement;
- solution description;
- demo or live links;
- a **YouTube video of at most 181 s**, public or unlisted;
- tooling and IDE;
- data and AI provenance.

**Optional fields:** GitHub repository, AI usage, MCP usage, data lifecycle, prompt library, Figma link.

The platform computes an **automated pre-judgment score**: 127 rules worth 357 points, mostly for completeness and disclosure. Its weight in finalist judging is **U**; the human rubric above is the official framework. The main point sources:
- **Text length:** problem and solution descriptions of at least 800 characters score 10 points each.
- **Video:** a YouTube link scores 10 points.
- **AI usage disclosures:** LLMs used (15), RAG techniques (12; a contextual-RAG bonus of 5; graph RAG 5), token optimization (10 + 6), prompt usage (10), agent frameworks (6), AI development-lifecycle framework (8).
- **Local LLM runtimes and open-weight models:** 5 points each, plus an Ollama bonus.
- **MCP:** servers built or used, and transports.
- **Data lifecycle:** about 25 short fields.
- **Team:** members, an NRB member, a female member.

**Policy for this plan.** Claim only what is genuinely built and used: AI Usage rule 13 penalizes misrepresentation. Points are a tiebreaker, not a design driver. Where a point source matches a real product need, the plan adopts it. Where it doesn't, the plan rejects it and accepts the lost points:
- **Adopted, because each serves a real need:**
  - MCP server (ADR-007);
  - local open-weight model via Ollama for offline resilience (ADR-002);
  - contextual chunk headers (ADR-005).
- **Rejected:** graph RAG, n8n and a lakehouse.

**Day-0 gate (C-00, now 1 h):**
- Confirm that BebshaX is **shortlisted** for Congress Day. Team and submission listings are not public; this is **U**.
- Confirm the track (ADR-014).
- Confirm the live-demo slot length and the venue internet and power situation.
- Confirm the Prompt Challenge rules.

## 2. Winning-project patterns (studied 8+)

| Project (award, V via official blog) | Pattern | Transfer to BebshaX |
|---|---|---|
| SalesShortcut (Google ADK 2025 Grand Prize) | ADK sequential pipeline with a dedicated **Fact Checker** stage, real actions, live WebSocket dashboard (README V) | Verifier stage before publishing; live run view |
| GreenOps (ADK Asia-Pacific) | Commander → sub-agents; **"forecast before action"** safety check; generates a report and deck (R) | Approval gate before costly runs; polished exportable artifact |
| TradeSageAI (ADK honorable mention) | Hypothesis → research → **contradiction agent** → synthesis; hybrid RAG on Cloud SQL Postgres (README V) | Critic that attacks findings; Postgres+pgvector evidence store |
| LORE (GitLab Grand Prize) | Router + 8 agents, 43 tests, dashboard; judge: "feels like a product" (V) | Rigor visible to judges: tests and eval dashboard |
| DocSync (GitLab Anthropic runner-up) | Detector/Writer/Reviewer with **confidence-gated human escalation** (V) | Low-confidence claims routed to user review |
| Time-Traveler (GitLab Most Technically Impressive) | Real deployment, structured blueprint handoffs, **user confirmation before deploy** (V/R) | Typed handoffs between nodes; human approval |
| RedAgent (GitLab Most Impactful) | Verifies AI-generated reports, closing the trust gap (V) | Positioning: trustworthy synthetic research |
| GraphDev (GitLab Anthropic Grand Prize) | Graph visualization UX praised by judges (V) | Live agent-graph and evidence-graph views |

**Synthesis.** Winners show four things together:

1. A real end-to-end loop.
2. A **trust/verification layer**.
3. A product-quality surface and artifact.
4. Visible engineering rigor.

None of them won on agent count. The research supports differentiating BebshaX on *verifiable synthetic research*, not on "many agents".

## 3. Agent-engineering guidance applied

- **Use the simplest thing that works.** Orchestrator-workers only where the task is broad (Anthropic, *Building effective agents*, V).
- **Multi-agent runs cost about 15× the tokens of chat** (versus about 4× for single agents), and token usage explains about 80% of variance (Anthropic, *multi-agent research system*, V). → Fan out *only* for persona panel and interviews, where breadth is the product. Budget tokens per run.
- **Context engineering**: clean sub-contexts, compaction, just-in-time retrieval by ID (V). → Each persona gets a fresh context; nodes pass evidence IDs, not full text.
- **Evals grade outcomes in the environment**, not agent self-reports (Anthropic, *Demystifying evals*, V). → Graders check DB state: citations resolve, report sections exist, run state is correct.
- **OpenAI guide**: maximize a single agent first; use a manager pattern; add guardrails and human handoff for high-risk actions (V). → We ship a single-agent baseline as an ablation (08 §5).

## 4. Synthetic-respondent science → product safeguards

| Source (titles V; claims limited to abstracts) | Implication |
|---|---|
| Argyle et al. arXiv:2209.06899 "Out of One, Many" | Conditioned "silicon samples" can approximate subgroup response *distributions*, so compare distributions |
| Park et al. arXiv:2411.10109 | Grounding in rich self-reports increases accuracy and reduces distortion, so ground personas in data and mark ungrounded fields |
| Brand, Israeli & Ngwe SSRN 4395751 (R) | WTP estimates are "often inaccurate, in some cases wrong-signed", so never present synthetic WTP as a market estimate |
| Santurkar et al. arXiv:2303.17548; Wang et al. arXiv:2402.01908 | Opinion skew, misportrayal and flattening, so measure diversity and flag homogeneity |
| Dominguez-Olmedo et al. arXiv:2306.07951 | LLM survey answers behave unlike human ones, so treat outputs as hypotheses and run sensitivity checks |

These map to safeguards S1–S7 in 05 §6. All synthetic outputs carry the `SYNTHETIC` label (03 BR-1).

## 5. Framework decision

Package versions are from PyPI (V, Dec 2026):

| | Google ADK 2.16 | LangGraph 1.3 | OpenAI Agents SDK 0.27 | PydanticAI 2.80 | Custom asyncio |
|---|---|---|---|---|---|
| Typed graph workflows | V: `Workflow` edges mixing agent and function nodes, typed schemas, `JoinNode` fan-out | **V**: `StateGraph`, conditional edges, `Send` fan-out with reducers | Manager pattern, not graphs | pydantic-graph | DIY |
| HITL pause/resume | V: `RequestInput` node | **V**: `interrupt()` + `Command(resume=…)`, persisted by checkpointer per `thread_id` | U | U | DIY |
| Persistence | Session service (DB-backed) | V: Postgres checkpointer 3.2.1 | U | U | DIY |
| Model breadth | Gemini-native, LiteLLM/local adapters (V adk.dev overview) | Broad (any provider through our adapter; Ollama local) | OpenAI-first | Broad | LiteLLM |
| Maturity for a 16-day build | 2.x is newer; graph API recent | **1.x stable**; Postgres checkpointer at 3.2.1 (V, PyPI, 14 Nov 2026) | Pre-1.0 | Stable | — |
| Mandated by CloudCamp? | No (§1) | No | No | No | — |
| License | Apache-2.0 (R) | MIT (V) | MIT | MIT | — |

### ADR-001: Primary orchestrator = LangGraph 1.x `StateGraph` (Python)

**Status:** Proposed. This revision follows the verified CloudCamp rules.

**Context.**
- CloudCamp mandates no vendor technology (§1.3), so the earlier reason for ADK — fit with a Google hackathon — no longer applies.
- With 16 days left, maturity and documented persistence outweigh novelty.
- LangGraph provides every primitive we need (V, docs.langchain.com/oss/python/langgraph):
  - a typed `StateGraph` with conditional edges;
  - `Send` for dynamic parallel fan-out, with reducers for the join;
  - `interrupt()` plus `Command(resume=…)` for HITL, persisted by a checkpointer keyed on `thread_id`;
  - `PostgresSaver` from `langgraph-checkpoint-postgres` 3.2.1, MIT.

**Decision.**
- LangGraph is the only orchestration framework.
- Deterministic logic (persona selection, statistics, citation resolution) runs in **plain function nodes**. LLM calls go through our own `ModelGateway` (05 §8), not LangChain model wrappers, so the framework controls the flow and we control the models.
- **Our Postgres `runs` / `run_steps` / `run_events` tables are the product's source of truth** for status, idempotency and UI streaming. The LangGraph checkpointer (same database, its own schema) holds working graph state only. `thread_id` = `run_id`.
- Node logic lives in `bebshax.agents.nodes` as pure async functions with typed I/O, independent of the framework.

**Spike gate.** AI-01 (≤ 4 h) must show `Send` fan-out over 24 items, `interrupt`/resume across a worker restart with `PostgresSaver`, and no repeated side effects for completed nodes. **Fallback:** if LangGraph fails AI-01, use a thin custom asyncio state machine over our `run_steps` table; the node functions are unchanged.

**Rejected alternatives.**
- Google ADK 2.x: capable, but there is no mandate here and its graph API is newer.
- Framework stacking.
- OpenAI Agents SDK: pre-1.0 and OpenAI-first.
- Fully custom orchestration as the first choice: it would re-implement HITL and resume.

### ADR-002: Models = Gemini via the official API; failover is compliant and explicit

**Decision.**
- **Default:** Gemini models through the Gemini API, accessed through our `ModelGateway` (05 §8). Gemini is chosen for its free tier and structured output, not because of a mandate; CloudCamp requires none.
- **Tiers.** Model IDs are config only, so Day 0 picks the IDs from the pricing page:
  - `fast` — the free-eligible tier, for persona panel and interviews.
  - `reasoning` — for planning, verification and synthesis. This may be paid.
  - `embed` — the embedding model.
- **Secondary:** one official OpenAI-compatible provider via LiteLLM (Groq candidate), each provider on its own account.
- **Local (now a real runtime tier, P1):** Ollama serving a small open-weight instruct model (choose at C-00 by licence and Bangla quality, e.g., a Qwen or Gemma family model). It runs the `fast` role for development, CI evals and the **venue-outage fallback**. Any run that uses it is labelled `degraded`. It is disclosed in the submission because it is genuinely used (§1.4).
- **REPLAY:** pre-recorded runs, always labelled.

**Facts behind the decision (V, pricing page).**
- Only some Gemini 4 tiers (Hydrogen, Live, Live Translate) are free.
- Limits apply per project.
- Exact RPM/RPD are **UNKNOWN**; read them from AI Studio on Day 0.

**Rules.**
- No key rotation and no unofficial aggregators (legacy L5/A1 removed).
- Any provider switch mid-run is recorded in `model_calls`, and the run is flagged `degraded=true` (legacy lesson M6).

### ADR-003: Topology = modular monolith (API + worker from one codebase) on Postgres

- **Rejected: microservices.** SalesShortcut used five services, but at four people we would pay network, contract and deploy cost for no scale need.
- **Rejected: Redis/Celery.** The queue uses a Postgres `jobs` table with `FOR UPDATE SKIP LOCKED`.

Details are in 04.

### ADR-004: Hosting = Google Cloud Run (api service + worker service) + managed Postgres with pgvector

- **Option B (zero-cost, default for the 16-day build):** Neon free tier.
- **Option A (if credits are available):** Cloud SQL for PostgreSQL with pgvector.
- CloudCamp mandates no cloud. Cloud Run is kept for scale-to-zero containers and simple revision rollback, and it gives a concrete "cloud readiness" story for the Scalability criterion.
- Frontend is a static build on Firebase Hosting.
- Pricing and quotas must be checked at C-00 (U). Details are in 07.

### ADR-005: Evidence retrieval = Postgres FTS + pgvector hybrid with RRF; no separate vector DB; no reranker in P0

**Rationale.**
- The corpus per run is small (tens to hundreds of chunks).
- Reciprocal-rank fusion needs no training.
- A reranker is added only if the 08 §3 retrieval eval shows recall@k below target.
- **Contextual chunk headers (P1, cheap).** At index time, each chunk is prefixed with a 1–2-sentence document/section context, generated by the `fast` model or deterministically from the title and heading, before FTS and embedding. This follows Anthropic's "Contextual Retrieval" (R; the paper reports large retrieval-failure reductions on its benchmarks). Keep it **only if** the 08 §3 retrieval eval shows a recall@k gain on our golden set; otherwise remove it and stop claiming it.
- Variable chunking means splitting on headings and paragraphs with a size cap; it is a real implementation detail, not a feature.

### ADR-006: Auth = Firebase Authentication (Google sign-in + email link)

**Decision.**
- The backend verifies ID tokens and authorizes by `workspace_id`.
- This replaces the legacy custom PBKDF2/OTP/refresh stack (P4), which was a large attack surface.
- **No demo-account security exemptions** (P5). The demo uses a normal account with a read-only seeded workspace.

**Fallback.** argon2id + short-lived JWT, if Firebase is disallowed.

### ADR-007: Protocols

- **MCP server: P1, built (AI-13, Samprity).** It exposes **read-only** tools `search_evidence`, `get_brief` and `select_personas` over the official `mcp` Python SDK 2.x (MIT, V, PyPI), using stdio for local IDEs and streamable HTTP behind the same auth for remote use. It wraps the existing service layer (no new logic), is scoped to one workspace token, and has no write tools. Value: founders and analysts can pull verified briefs into their own agents or IDEs. That is a genuine distribution path for the business model (03 §9), and CloudCamp's submission form asks for MCP usage.
- **Consuming third-party MCP servers:** still rejected for P0/P1. It adds an untrusted tool surface.
- **A2A:** **Rejected**. We have no independently operated remote agents.

### ADR-008: Persona selection = lexical (BM25 + TF-IDF fusion) default; NMF only as ablation

See 01 §2 and 05 §4.

### ADR-009: Observability = OpenTelemetry → Cloud Trace + structured logs + product telemetry tables

- **Product telemetry tables:** `run_events` and `model_calls`.
- **Langfuse:** P2 optional (Hobby plan is free with 50k units/month, V).
- Only one tracing backend runs at a time.

### ADR-010: Streaming = Server-Sent Events from `run_events` with `Last-Event-ID` resume

- WebSockets are not needed; traffic is server → client only.
- The UI shows **structured progress and outputs, never raw chain-of-thought**.

### ADR-011: Frontend = React 19 + Vite + TypeScript + TanStack Router/Query + Tailwind + shadcn/ui + MSW

- Next.js is rejected: no SSR or SEO need; the SPA is simpler to host and mock.

### ADR-012: Contracts first

- Contract files are the single source of truth.
- TypeScript types and MSW mocks are generated from them, and CI checks Pydantic models against them (INF-03).
- Each file has one owner. Every change needs review from its consumers.

| File | Owner | Required reviewers |
|---|---|---|
| `contracts/openapi.yaml` | Pantha | Tayeb, Samprity |
| `contracts/events.schema.json`, `contracts/agent/*.schema.json`, `contracts/fixtures/*.jsonl` | Samprity | Tayeb, Pantha |

### ADR-013: Localization = Bangla UI and brief output; Bengali-speaking regional proxy panel; honest region labels

**Context.**
- CloudCamp requires a "Bangla or localization consideration" (§1.3).
- The demo market is Dhaka.
- **No Bangladesh Nemotron persona set exists.** The published sets cover USA, Japan, India, Singapore, Korea, Brazil, France, Germany, UK, Vietnam and others (V, HF collection, Dec 2026).

**Decision.**
1. **Persona packs:**
   - USA (existing);
   - **"Bengali-speaking India (proxy)"**: `nvidia/Nemotron-Personas-India`, CC-BY-4.0, revision `adefeef…`, en_IN split, filtered to `state = West Bengal` or `first_language = Bengali` (exact field values verified at ML-06).
   - Every panel built from the proxy pack shows **"Regional proxy — Bengali-speaking India, not Bangladesh residents"**, in addition to the SIMULATION badge (BR-1 and BR-15).
2. **Language.**
   - Study text in Bangla or English is accepted.
   - The brief and UI chrome are available in **Bangla (bn) and English**, using i18n message catalogs.
   - Persona responses are generated in the study language. The statistics are language-independent (structured answers).
3. **Evaluation.**
   - The selector golden set gets 10 Bangla or Banglish queries.
   - A Bangla output check (08 §3) verifies the language and that the labels are preserved.
   - No claim is made about Bangladesh-population fidelity.

**Rejected alternatives.**
- Synthesizing "Bangladeshi personas" with an LLM: ungrounded, so it would violate BR-8 and AI Usage rule 6.
- Silently relabelling Indian personas as Bangladeshi.

### ADR-014: Track = CommerceSphere AI → "Customer Genome" (unified customer intelligence and segmentation)

**Context.**
- The platform lists 11 domains, each with challenges. The Eligibility policy names 5 official tracks (EdTech, MarTech, HealthTech, E-Commerce, InfoTech). This inconsistency is recorded as **U**.

**Decision.**
- Use the domain **CommerceSphere AI**, challenge **Customer Genome**.
- If the secretariat maps it to the policy list, it maps to **E-Commerce** or **MarTech**.
- BebshaX is segment-level *pre-research* customer intelligence for SMEs, which fits the challenge.

**Alternatives.**
- GrowthPilot: weaker fit, because we do not execute campaigns.
- DemandIQ: we explicitly do not forecast demand (BR-4), so this would invite misrepresentation.

**Confirm at C-00** which track the team actually registered. A registered track overrides this ADR.

## 6. Architecture versus simpler baselines

| Option | What it can do | What it cannot do | Verdict |
|---|---|---|---|
| **B0: single chat prompt** ("act as 10 customers") | Fast | Not independent samples (one context means homogenized answers, S2); no citations; no reproducibility | Baseline for ablation only |
| **B1: single agent + tools** (one LLM loop calling select/search/interview/stats) | Simple, cheaper | Long-context drift over N personas; no enforced verify-before-publish; one failure kills the run; weaker parallelism | Ablation arm A1 in 08 §5 |
| **B2: fixed sequential workflow** | Deterministic | Cannot replan when evidence is missing or findings are fragile | Subsumed: our graph *is* mostly deterministic |
| **Chosen: graph workflow** — deterministic backbone + LLM nodes only where needed + parallel persona fan-out + verifier gate + one bounded replan | Independence, enforced verification, resume and HITL, parallel latency | More moving parts | Justified only by measurable gains in 08 §5 (citation validity, fabricated-claim rate, diversity, wall-clock). If the ablation shows no gain, simplify. |

LLM-backed nodes are capped at **5 roles**: Planner, Evidence Analyst, Persona Respondent, Critic/Verifier, Synthesizer. Everything else is a deterministic function node.

## 7. Risks recorded here

| ID | Risk | Mitigation |
|---|---|---|
| R1 | Shortlist status, registered track and live-demo slot length are unknown (§1.4); the 14 Dec finalist edit window is only 4 days away | C-00 within hours. The submission dossier (SUB-01) and video (SUB-02) describe only what exists by 14 Dec; planned items are labelled "planned". |
| R1b | Misrepresentation rule (AI Usage 6/13) — overstating features or results could disqualify | BR-1/4/12/15; pre-judging fields list only shipped features; SUB-01 is reviewed against the repo by Sazid |
| R2 | Gemini free-tier limits unknown | Budget per run (05 §8); cache; local and REPLAY modes; measure in EV-05 |
| R3 | LangGraph checkpointer or interrupt semantics differ from expectations (e.g., node re-execution on resume) | AI-01 spike; pin versions; idempotency through `run_steps` keys; asyncio fallback |
| R4 | Synthetic outputs mistaken for market evidence | BR-1 labelling, S1–S7 safeguards, UI badges, report disclaimer |
| R5 | No Bangladesh persona data; the Bengali-speaking India proxy may misrepresent Dhaka consumers | ADR-013 proxy label on every panel and brief; no population-fidelity claims; the validation plan always recommends real local interviews |
| R6 | 16 days is too short for the original 431 h of P0+P1 work | Re-scoped in 09 §1 to ≈ 410 h (P0 ≈ 367 h, P1 ≈ 43 h), including Tayeb's FE-13 frontend cleanup/performance pass: interviews and web search moved to unscheduled stretch, ops trimmed, cut order in 09 §6, daily burn-down (A-2), feature freeze on 22 Dec |
| R7 | Venue network or power failure on 26 Dec | Local Ollama tier + local Postgres on the demo laptop (07 §5) + labelled REPLAY; video as last resort |

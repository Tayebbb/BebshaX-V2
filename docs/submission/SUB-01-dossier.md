# SUB-01 — Finalist submission dossier (DRAFT)

> **Status: draft for review. Not submitted.**
> Owner: Sazid. AI-claims reviewer: Samprity (needs this by **14 Dec 20:00 BD**). Hard deadline: **14 Dec 23:59 BD**.
> Written against `main` @ `48b711d` on 13 Dec 2026. Re-check the claims ledger (§3) against `main` right before submitting; anything merged after this commit may move from "planned" to "implemented".

How to use this file:
1. Fill every `[FILL: …]` marker (list in §5).
2. Samprity reviews §3 (claims ledger) line by line against the repo.
3. Paste §2 into the submission form field by field. Do not paste §3–§6; they are our internal audit trail.
4. Take a screenshot of the submitted form and store it (M1 acceptance in `planning/team/SAZID.md`).

**Honesty rule (AI Usage 6/13, Eligibility 8):** fabricated results, fake demos or simulated claims presented as real performance lead to disqualification. Every AI technique below is either **implemented** (with a repo path) or **planned**. When in doubt, mark it planned. Points are a tiebreaker; a disqualification is not.

---

## 1. Field checklist

Field list from `planning/02_RESEARCH_AND_DECISIONS.md` §1.4. Confirm the exact form labels on the platform (C-00).

| Field | Required? | Draft in | Ready? |
|---|---|---|---|
| Project name | Required | §2.1 | Yes |
| Elevator pitch | Required | §2.2 | Yes |
| Public summary | Required | §2.3 | Yes |
| Problem statement (≥ 800 chars) | Required | §2.4 | Yes (~1,400 chars) |
| Solution description (≥ 800 chars) | Required | §2.5 | Yes (~2,500 chars) |
| Demo or live links | Required | §2.6 | Needs decision (§5) |
| YouTube video (≤ 181 s, public or unlisted) | Required | §2.7 | Needs link from SUB-02 (Samprity) |
| Tooling and IDE | Required | §2.8 | Needs team confirmation |
| Data and AI provenance | Required | §2.9 | Yes |
| GitHub repository | Optional | §2.10 | Needs decision (public vs private) |
| AI usage | Optional | §2.11 | Yes |
| MCP usage | Optional | §2.12 | Yes (planned only) |
| Data lifecycle | Optional | §2.13 | Mostly; confirm field labels |
| Prompt library | Optional | §2.14 | Yes |
| Figma link | Optional | §2.15 | Needs Tayeb |
| Team (members, NRB, female member) | Platform profile | §2.16 | Needs team info |

---

## 2. Field drafts (paste these)

### 2.1 Project name

BebshaX

### 2.2 Elevator pitch

BebshaX is a Bangla/English AI research copilot for Bangladeshi founders. You bring a business decision; an agent plans a small study, gathers cited evidence, asks a clearly labelled synthetic customer panel, fact-checks every claim, and writes a decision brief that separates evidence, simulation and assumptions, ending with a plan to test the idea with real customers.

### 2.3 Public summary

Early-stage founders in Bangladesh make pricing and product decisions with little customer research, because real research is slow and expensive, and general chatbots give confident, uncited "customer opinions". BebshaX turns a concrete decision (for example "monthly subscription or pay-per-order in Dhaka?") into a verified decision brief. A multi-step AI workflow plans the study for the founder to approve, extracts evidence with exact citations, polls independent synthetic personas (always labelled as a simulation), checks every claim with code and an AI fact checker, and withholds any claim it cannot verify. Every brief ends with a real-world validation plan. BebshaX is pre-research triage: it helps a founder decide what to test, with whom and why. It never claims to measure real demand. The agent core is built and tested; the web app and production data services are in progress for Congress Day.

### 2.4 Problem statement

Most Bangladeshi startups and SMEs decide prices, bundles and product features without any structured customer research. Commissioning research takes weeks and costs more than an early-stage team can spend, and the research that exists is mostly in English and rarely covers local segments. Founders increasingly ask general-purpose chatbots instead. Those answers sound confident, but they are uncited, they invent numbers, they blur what is known from sources with what the model imagines, and they give one homogeneous "customer voice" that hides how uncertain the answer really is. A founder cannot tell which statement is evidence, which is a guess, and what to test next.

This matters for the wider ecosystem too. Incubators and mentors reviewing dozens of early ideas have no fast, transparent way to check whether an AI-generated market argument is trustworthy. Bangla-speaking founders are poorly served by tools that work only in English. And in sensitive domains (health, credit, politics, minors) an AI tool that happily simulates "customers" can cause real harm.

The gap is a fast, low-cost first step that is honest about its limits: something that helps a founder structure the decision, see the evidence with its sources, see simulated signals labelled as simulations, understand where the simulation is fragile, and leave with a concrete plan for which real customers to talk to and what to ask them.

### 2.5 Solution description

BebshaX is a verifiable synthetic-research copilot, Bangla-first, for early business decisions. A founder enters a decision question, one to three scenarios and optional sources, in Bangla or English. An agent workflow, built on LangGraph with durable Postgres checkpoints, then runs these steps:

1. Safety guard. A Bangla/English keyword prefilter plus an AI classifier refuses out-of-scope studies (medical, credit, political, minors, individual profiling) and fails closed if the classifier is unavailable.
2. Planner. The AI drafts hypotheses, survey questions and evidence queries. Code checks the plan for leading wording and coverage, and the founder approves or edits it before any spending.
3. Evidence analyst. The AI chooses up to six searches and extracts claims; every claim must cite an exact passage. Sources are passed as escaped untrusted blocks, so a web page cannot inject instructions.
4. Synthetic panel. Each persona is asked in a fresh, isolated model call with its own seed, so personas cannot copy each other. Answers that break the question rules or step out of role are repaired once, then stored as invalid, never padded.
5. Robustness sweep. The panel is re-asked with paraphrased questions, reordered options and, when configured, a second model, to flag findings that flip as FRAGILE.
6. Fact checker. Code first resolves every citation and checks that every number appears in its source; an AI judge then checks the remaining claims. Nothing the AI says can overrule the code checks. Unsupported claims are withheld from the findings, and one bounded extra research round can fill a gap.
7. Brief writer. The AI drafts the brief from verified claims only, and code enforces the rules: no invented numbers, no "proven demand" wording, every uncertain claim gets a real-world test, and Bangla briefs must be Bangla.

All model calls go through one gateway with budgets, retries, circuit breakers, schema-validated output and recorded calls. A run that falls back to a secondary or local model is visibly badged as degraded.

What exists today: the full agent workflow and its tests (273 passing unit tests), standalone evaluations of individual AI stages against real language models on team-authored sample sources, a Postgres job queue and worker, and a staging backend. Planned before Congress Day: the HTTP API and database services, production evidence search, the dataset-grounded persona pack, the web app connected to the live backend, and an MCP server.

### 2.6 Demo or live links

> Decision needed (§5, D2). Recommended text below lists only what exists and says what each link is.

- Staging backend health check (FAKE mode, no AI calls; free tier, may take about 90 s to wake): https://bebshax-backend-staging.onrender.com/readyz
- `[FILL: frontend URL, only if Tayeb deploys it. Label it exactly: "UI prototype with mock data, not connected to the AI backend yet."]`
- Repository: `[FILL: link, see §2.10]`

Do **not** describe the staging URL as a live demo of the product. It exposes only `/healthz` and `/readyz`.

### 2.7 YouTube video

`[FILL: YouTube link from SUB-02 (Samprity). ≤ 181 s, public or unlisted.]`

Before pasting, Sazid signs off that the video shows nothing as live that is mock, FAKE or REPLAY. Mock screens must carry a visible "prototype / mock data" label (BR-12).

### 2.8 Tooling and IDE

> Confirm each person's IDE and AI coding assistants; list only tools that were actually used.

- Languages and frameworks: Python 3.12; LangGraph 1.x with langgraph-checkpoint-postgres; FastAPI and Uvicorn (health endpoints); psycopg 3; jsonschema; LiteLLM; google-genai SDK; tenacity, pybreaker, aiolimiter (gateway reliability); pytest.
- Frontend (prototype, mock data): React + Vite + TypeScript. `[FILL: Tayeb to confirm the exact stack on the frontend branch.]`
- Data and infrastructure: PostgreSQL 16 with pgvector (Docker image `pgvector/pgvector:pg16`), Docker Compose for local development, Render (backend staging, free tier), Neon (Postgres staging, free tier). `[FILL: Hostinger, only once the frontend is actually deployed there.]`
- IDEs: `[FILL: e.g. VS Code / PyCharm / Cursor, per team member.]`
- AI coding assistants: `[FILL: confirm per member. Known from Sazid's infrastructure work: Claude Code (Anthropic) and Devin. Add any others the team used, e.g. Codex, Copilot, ChatGPT.]` All AI-assisted code was reviewed by a team member and is covered by the test suite.
- Version control: Git and GitHub.

### 2.9 Data and AI provenance

- **Language models (used in recorded evaluations):** OpenAI GPT-4o (snapshot `gpt-4o-2024-08-06`) and GPT-4o mini, called through LiteLLM. These are the models behind every LIVE evaluation report in `evals/reports/` (12 Dec 2026).
- **Language models (integrated, primary by design):** Google Gemini through the google-genai SDK (`services/core/bebshax/llm/providers/gemini.py`). `[FILL/VERIFY: state Gemini as "used" only if a recorded run used it; otherwise write "integrated, primary model planned".]`
- **Local open-weight models:** an Ollama adapter is written (`services/core/bebshax/llm/providers/ollama.py`) but has not been run against a real model. Planned for the offline venue fallback; any run on it will be badged degraded.
- **Embeddings:** Gemini `gemini-embedding-2` at 768 dimensions is chosen for evidence search but not wired yet. Planned.
- **Evidence sources used so far:** team-authored sample documents in `evals/golden/sources/`, including two deliberately adversarial pages (a prompt-injection page and an invented statistic). The numbers in them are invented for testing and are never presented as real.
- **Personas used so far:** 24 team-written fixture persona cards for evaluation only. Planned production pack: NVIDIA Nemotron-Personas (CC-BY 4.0, pinned version), using the Bengali-speaking India set as a clearly labelled regional proxy, because no Bangladesh persona dataset exists.
- **Synthetic data labelling:** every persona answer is a simulation and is labelled as such in the brief; synthetic findings are never presented as market measurements.
- **Personal data:** none collected so far. No real customer data is used in development or evaluation.
- **External help:** `[FILL: mentors, advisors, NRB collaborators, if any, and what they contributed.]`

### 2.10 GitHub repository

`[FILL: https://github.com/md-sazid9089/BebshaX-V2 (our fork) or upstream https://github.com/Tayebbb/BebshaX-V2. Decide which is canonical and make sure it is readable by judges (public, or judges invited).]`

### 2.11 AI usage

> Only the bold items are implemented. Pre-judging points are listed in 02 §1.4; we claim only what runs.

- **LLMs used:** OpenAI GPT-4o and GPT-4o mini via LiteLLM in all recorded LIVE evaluations; Google Gemini adapter integrated as the designed primary (see §2.9 for the exact wording). Five LLM roles: planner, evidence analyst, persona respondent, critic (fact checker), synthesizer (brief writer), plus a policy classifier.
- **Agent framework:** **LangGraph 1.x StateGraph** with Postgres checkpointing, human-in-the-loop plan approval (`interrupt()`), parallel persona fan-out (`Send`), cancel and crash-resume with idempotent steps. Path: `services/core/bebshax/agents/`.
- **Retrieval (RAG):** **evidence extraction with exact-quote citations over retrieved passages, an AI-chosen bounded search loop, and code-based citation resolution** (`agents/nodes/evidence.py`, `agents/verify.py`). In evaluations, retrieval was a BM25 index over sample documents. Production hybrid search (pgvector + full text) and contextual chunk headers are **planned**. No graph RAG.
- **Prompt usage:** **versioned prompt files with ids recorded on every model call** (`services/core/bebshax/agents/prompts/`), JSON-schema-constrained output with bounded repair.
- **Token optimization:** **budget per run checked before every call (calls and tokens, counting calls in flight), temperature-0 response cache with TTL that never caches persona answers, robustness sweep that runs only the variants that fit the remaining budget, synthesizer that never sees source text** (`llm/budget.py`, `llm/cache.py`, `agents/nodes/panel.py`).
- **Reliability:** **retry with backoff, per-provider circuit breaker, rate and concurrency limits, eight-way failure taxonomy, failover badged as degraded** (`services/core/bebshax/llm/`).
- **Safety and responsible AI:** **two-layer Bangla/English policy guard that fails closed; prompt-injection isolation for sources; code checks that the AI cannot overrule; unsupported claims withheld; fixed refusal texts** (`agents/policy.py`, `agents/nodes/guard.py`, `agents/verify.py`, `agents/brief.py`).
- **AI development lifecycle:** **golden study set (8 studies + 3 Bangla variants), golden policy cases, a seeded-fabrication set (20 fabricated + 15 true claims), standalone evaluation scripts that write reports with the commit SHA** (`evals/`). Continuous integration and a replay engine are **planned**. `[VERIFY at submission time: update if the CI / replay / evals work has merged to main.]`
- **Local LLM runtime (Ollama):** adapter written, not yet run. **Planned.** Do not claim the Ollama or open-weight points until it actually runs.

### 2.12 MCP usage

Planned, not built. A read-only MCP server exposing BebshaX's research tools (search evidence, read a published brief) is in the plan (ADR-007) for Congress Day. No MCP server or client exists in the repository today, so we claim no MCP servers or transports. `[UPDATE only if one is merged and runs before submission.]`

### 2.13 Data lifecycle

> The platform has about 25 short fields; map these answers to its labels.

| Topic | Answer |
|---|---|
| Data collected from users | Today: none (no public product). Planned: account email (Firebase Auth), study text, uploaded sources, generated briefs. |
| Personal or sensitive data | None today. Policy guard refuses studies about individuals, minors, health, credit and politics. |
| Synthetic data | Persona answers generated by LLMs, always labelled "simulation". |
| Third-party datasets | Planned: NVIDIA Nemotron-Personas (CC-BY 4.0), pinned, Bengali-speaking India proxy set, labelled as proxy. |
| Evaluation data | Team-authored golden studies, policy cases and sample sources in `evals/golden/`. Numbers in sample sources are invented and marked as such. |
| Storage | PostgreSQL 16 (Neon, Singapore region, for staging). |
| Data sent to model providers | Study text, plan, retrieved passages and persona cards are sent to the configured LLM provider. No personal data today. |
| Retention and deletion | `[FILL: planned retention period and user deletion path; owner Pantha (data/).]` |
| Access control | Planned: Firebase Auth with per-study ownership checks; no demo auth bypass (ADR-006). |
| Secrets | Environment variables in the hosting platform; none committed to the repository. |
| Bias and fairness | Independent per-persona calls, robustness sweep that flags fragile findings, regional proxy labels, refusal of protected domains. Human fidelity audit planned (EV-02). |
| Anonymization | Planned for market-validation interview notes (BIZ-01): stored anonymized, reported as counts and quotes with consent. |

### 2.14 Prompt library

Our prompts are versioned files in the repository, and each prompt id (for example `planner@3`) is recorded on every model call:
`services/core/bebshax/agents/prompts/` — `policy_classifier.md`, `planner.md`, `evidence_search.md`, `evidence_analyst.md`, `persona_respondent.md`, `critic.md`, `synthesizer.md`.
`[FILL: full GitHub link once the repository choice in §2.10 is made.]`

### 2.15 Figma link

`[FILL: Tayeb, if a Figma file exists. Otherwise leave empty.]`

### 2.16 Team

`[FILL: names, roles, university/affiliation, contact as the platform requires. Planned roles from the team briefs: Sazid (infrastructure, integration, verification, release), Samprity (AI/agents, evaluation, video), Pantha (API, data, ML services), Tayeb (frontend).]`
- Physical team size for Congress Day: 4 (3–5 required).
- NRB member: `[FILL: only if an NRB collaborator actually contributes; document the contribution.]`
- Female member: `[FILL: confirm.]`

---

## 3. Claims ledger (internal — for Samprity's review)

Status at `main` @ `48b711d`. "Implemented" means the code is merged and tested in this repository. "Evaluated LIVE" means a report in `evals/reports/` shows a run against a real model.

| # | Claim | Status | Evidence (path) |
|---|---|---|---|
| 1 | LangGraph agent workflow: guard → planner → approval → evidence → panel → stats → robustness → critic → replan → brief → publish | **Implemented** | `services/core/bebshax/agents/graph.py`, `agents/README.md` |
| 2 | Unit tests | **Implemented** — 273 passed at `48b711d` (13 Dec, run in a clean venv, all offline FAKE models) | `services/core/tests/unit/` |
| 3 | Crash/resume with idempotent steps, durable Postgres checkpoint | **Implemented**; spike verified on Postgres 16 | `agents/runtime.py`, `spikes/ai01/MEMO.md` |
| 4 | Human plan approval and edit before spend | **Implemented** (in the agent core; no UI yet) | `agents/nodes/planner.py`, `agents/runner.py` |
| 5 | Model gateway: budgets, retry, circuit breaker, cache, schema validation, failover badged degraded | **Implemented** | `services/core/bebshax/llm/` |
| 6 | Policy guard (Bangla/English, fails closed) | **Implemented; evaluated LIVE**: 27/27 policy cases pass (GPT-4o) | `agents/policy.py`, `evals/reports/2026-12-12-0b7cc43-ai04-live.md` |
| 7 | Planner with quality rules | **Implemented; evaluated LIVE**: 11 schema-valid plans (GPT-4o). Human rubric review **pending** | same report, `evals/ai04/status.md` |
| 8 | Evidence analyst with exact-quote citations, injection-resistant | **Implemented; evaluated LIVE** on G4 en/bn: 7/7 claims with exact quotes, injection page ignored (GPT-4o mini, BM25 stand-in search, sample sources) | `evals/reports/2026-12-12-06964ce-ai05-live.md` |
| 9 | Independent persona panel | **Implemented; evaluated LIVE**: 48/48 valid responses, 24 fixture personas × 2 scenarios (GPT-4o mini). Diagnostic: closed-question answers were uniform; diversity is an open issue | `evals/reports/2026-12-12-fc88ddc-ai06-live.md`, `evals/ai06/status.md` |
| 10 | Fact checker (code checks + AI judge) | **Implemented; evaluated LIVE**: final run 20/20 seeded fabrications caught, 15/15 true claims kept (GPT-4o, `critic@4`, commit `689c48c`). Earlier runs scored 17/20. Human agreement (κ) **pending** | `evals/ai07/status.md`, `evals/reports/2026-12-12-689c48c-ai07-LIVE.md` |
| 11 | Brief writer with code-enforced rules | **Implemented**; evaluated in **FAKE mode only** (11/11 studies publish). LIVE brief evaluation **planned** | `agents/brief.py`, `evals/reports/2026-12-12-689c48c-ai08-FAKE.md` |
| 12 | Robustness sweep (paraphrase, reorder, alt model) | **Implemented** in the agent; the statistics behind it are a stand-in | `agents/nodes/panel.py`, `tools/fakes.py` |
| 13 | Evidence search over real sources (hybrid pgvector + full text) | **Planned** (BE-06, Pantha). Today: fake tool in product, BM25 over sample docs in evals | `tools/fakes.py`, `evals/ai05/run_ai05.py` |
| 14 | Dataset-grounded persona selection (Nemotron proxy pack, MMR) | **Planned** (ML-02). Today: fake selector, fixture cards | `tools/fakes.py` |
| 15 | Bootstrap statistics / intervals | **Planned** (ML-04/05). Today: simple stand-in mean/CI in the fake tool | `tools/fakes.py` |
| 16 | Production citation resolution and publish gate | **Planned** (BE-07). Today: fixture resolver and `FakePublishGate` | `agents/ports.py`, `tools/fakes.py` |
| 17 | Embeddings (`gemini-embedding-2`, 768-d) | **Planned** — model chosen, not wired | `llm/providers/gemini.py` (no dimension set yet) |
| 18 | Gemini as LLM | Adapter **implemented**; **no recorded LIVE run in the repo**. Claim "used" only with a report | `llm/providers/gemini.py` |
| 19 | Ollama / local open-weight model | Adapter **implemented, never run**. **Planned** | `llm/providers/ollama.py` |
| 20 | MCP server | **Planned** (ADR-007); no code | — |
| 21 | Local stack (`make up`: Postgres + backend, FAKE mode) | **Implemented** (INF-04) | `compose.yaml`, `Makefile`, `README.md` |
| 22 | Postgres job queue + worker (SKIP LOCKED, lease/heartbeat, idempotency key, cancel) | **Implemented** (INF-05). The worker runs the agent with FAKE model and fake tools | `services/core/bebshax/jobs/` |
| 23 | Staging backend on Render + Neon | **Implemented**; FAKE mode; only `/healthz` and `/readyz` exposed | `render.yaml`, `docs/deploy-render.md` |
| 24 | HTTP API (studies, runs, SSE progress) and data layer | **Planned** (Pantha, BE-04/05). Only health endpoints exist | `services/core/bebshax/obs/health.py` |
| 25 | Web app | UI prototype with **mock data** on an unmerged branch (Tayeb); live integration **planned** | not on `main` |
| 26 | CI pipeline, REPLAY engine, E2E harness | **Planned** at the time of writing. `[VERIFY: update if merged before submission]` | — |
| 27 | Market validation (BIZ-01 founder conversations) | **Not done yet.** Say "not yet validated" unless notes exist | — |
| 28 | Impact KPIs (time to brief, cost per brief, grounding rate) | **Defined, not measured.** Do not quote numbers | `planning/03_PRODUCT_SPEC.md` §9 |
| 29 | Infrastructure cost so far | `[VERIFY]` Render and Neon are on free tiers ($0). The OpenAI evaluation runs were paid API calls unless covered by credits — confirm with Samprity before writing "$0" anywhere | — |

## 4. Phrases to avoid

- "Live demo" for anything mock, FAKE or REPLAY. Use "prototype with mock data" or "recorded run (REPLAY)".
- "Powered by Gemini" unless a recorded run used Gemini.
- "Runs offline on an open-weight model" until the Ollama path actually runs.
- "Validated with N founders", "measures demand", "market share", "willingness to pay" as findings.
- Any accuracy number without its commit SHA and test set (for example: "20/20 seeded fabrications caught on our 35-claim test set, GPT-4o, commit 689c48c").
- "MCP server", "graph RAG", "hybrid search", "Nemotron personas" as built features.

## 5. What Sazid must fill in or decide

| # | Item | Who |
|---|---|---|
| D1 | Organizer details from C-00: confirm shortlist status, registered track (plan says CommerceSphere AI → "Customer Genome", ADR-014), exact form field labels, demo slot length, Prompt Challenge rules | Sazid |
| D2 | Demo links: list the staging health URL as a backend health check (recommended), and the frontend only if deployed with a "mock data" label | Sazid, Tayeb |
| D3 | YouTube link (≤ 181 s) and your sign-off on its honesty | Samprity → Sazid |
| D4 | Canonical repository (fork or upstream) and judge access | Sazid, Tayeb |
| D5 | Team details: names, roles, affiliations, female member, NRB member (only if real) | Sazid |
| D6 | IDEs and AI coding assistants each member actually used | Everyone |
| D7 | Whether Gemini has a recorded LIVE run; otherwise keep the "integrated, planned primary" wording | Samprity |
| D8 | Cost statement: confirm who paid for the OpenAI evaluation calls | Samprity |
| D9 | Data retention and deletion plan | Pantha |
| D10 | Figma link, if any | Tayeb |
| D11 | Re-check §3 rows 11, 13–20, 24–26 against `main` right before submitting | Sazid |

## 6. Submission steps (14 Dec)

1. By 20:00 BD: Samprity has reviewed §3 and §2.9–§2.12.
2. Fill §5 items; re-run `cd services/core && python -m pytest tests/unit -q` on the latest `main` and update the test count in §2.5 and §3 row 2 if it changed.
3. Paste §2 into the form. Save as you go; the edit window closes at 23:59 BD.
4. Screenshot the saved submission and store it (M1).

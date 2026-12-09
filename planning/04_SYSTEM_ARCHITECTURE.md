# 04 — System Architecture

This file is canonical for topology, modules, frontend and backend structure, and the job lifecycle. The agent graph is in 05, the schemas in 06, and deployment and security in 07.

## 1. System context

```mermaid
flowchart LR
  U[Founder / PM<br/>browser] -->|HTTPS| W[BebshaX Web SPA]
  J[Judge / viewer] -->|read-only demo workspace| W
  W -->|REST + SSE, Firebase ID token| API[BebshaX API + Worker]
  API -->|verify token| FA[(Firebase Auth)]
  API -->|LLM + embeddings| GM[(Gemini API)]
  API -.->|failover, official key| G2[(Secondary provider via LiteLLM)]
  API -.->|dev/offline| OL[(Ollama local)]
  API -->|fetch user URLs / search P1| WEB[(Public web / search API)]
  API --> PG[(Postgres + pgvector)]
  API --> OBJ[(Object storage: persona pack, uploads, exports)]
  API --> OT[(Cloud Logging / Trace)]
```

Trust boundaries:

- The browser.
- External web content and user files, which are untrusted *data*.
- LLM output, which is untrusted until it passes schema validation.

Our services and database sit inside the boundary. Section 6 of 07 covers this in detail.

## 2. Containers (modular monolith, ADR-003)

```mermaid
flowchart TB
  subgraph Web[apps/web — React SPA - Tayeb]
    R[Routes + views] --> Q[TanStack Query client<br/>generated from OpenAPI]
    R --> S[SSE run-stream hook]
  end
  subgraph Py[backend — one Python package, two processes]
    subgraph APIp[API process - FastAPI]
      A1[api/ routers] --> D[domain/ services]
      MCP[mcp/ read-only MCP server<br/>/mcp streamable HTTP] --> T
    end
    subgraph WK[Worker process]
      JR[jobs/ runner<br/>SKIP LOCKED] --> ORC[agents/ LangGraph StateGraph<br/>PostgresSaver checkpoints]
      ORC --> N[agents/nodes]
      N --> T[tools/ typed tool registry]
      T --> PS[ml/ persona selector]
      T --> SIM[ml/ stats + robustness]
      T --> EV[evidence/ ingest + hybrid retrieval]
      N --> LLM[llm/ model gateway<br/>Gemini · secondary · Ollama]
    end
    D --> DB[(data/ repositories)]
    JR --> DB
    ORC -->|append| RE[run_events]
  end
  Q -->|REST| A1
  S -->|SSE| A1
  DB --> PG[(Postgres + pgvector)]
  RE --> PG
```

Module rules. CI enforces them with `import-linter` contracts.

| Module | Owner | May import | Must not import |
|---|---|---|---|
| `api` | Pantha | `domain`, `contracts` models | `agents`, `llm` |
| `domain` (studies, runs, briefs, sources) | Pantha | `db` | `api`, `agents` |
| `db` (SQLAlchemy models, repos, migrations) | Pantha | — | everything else |
| `jobs` (runner, worker entrypoint) | Sazid | `domain`, `agents.entry` | `api` |
| `demo` (ReplayService, DemoService, seed) | Sazid | `domain`, `db` | `agents`, `llm` |
| `agents` (workflow, nodes, prompts) | Samprity | `tools`, `llm`, `domain` read/write ports | `api`, `db` directly |
| `llm` (gateway, routing, budget, cache) | Samprity | — | `domain`, `db` (writes go through an injected `ModelCallSink` port) |
| `tools` (registry, schemas, permissions) | Samprity | `personas`, `simulation`, `evidence` | `api` |
| `personas`, `simulation`, `evidence` | Pantha | `db` (evidence only) | `agents`, `llm`¹ |

¹ `evidence` needs embeddings. It receives an `Embedder` port that `llm` implements, so it never imports `llm` directly.

**Why one package with two processes.**
- Shared typed models, one deploy artifact and one migration path.
- The worker can be scaled or restarted without affecting API latency, and long runs never block the API.
- This is the simplest topology that supports resume (FR-12).

## 3. Frontend (owner Tayeb)

**Stack (ADR-011).**
- React 19, Vite and TypeScript (strict).
- TanStack Router for file-based typed routes, and TanStack Query for server state.
- Zustand only for transient UI state (panel layout).
- Tailwind with shadcn/ui on Radix primitives.
- Recharts for distributions and intervals; React Flow for the run graph and evidence graph.
- Firebase Web SDK for auth.
- MSW for mocks.
- `openapi-typescript` with `openapi-fetch`, which generate types from `contracts/openapi.yaml`.

### Routes

| Route | View | Key components | P |
|---|---|---|---|
| `/` | Landing + sign-in + "Open demo workspace" | `AuthCard`, `SimulationDisclaimer` | P0 |
| `/studies` | Study list (cursor-paginated) | `StudyTable`, `EmptyState` | P0 |
| `/studies/new`, `/studies/:id/edit` | Study framing form | `DecisionQuestionField`, `ScenarioEditor` (1–3), `FacetPicker`, `SourceUploader` | P0 |
| `/studies/:id/plan/:runId` | Plan review / edit / approve (HITL) | `PlanEditor` (hypotheses, questions, panel spec, budget), `ApproveBar` | P0 |
| `/runs/:runId` | **Live run** | `RunGraph` (node states), `EventTimeline`, `BudgetMeter`, `PanelProgressGrid`, `CancelButton`, `ModeBadge` (LIVE/REPLAY/DEGRADED) | P0 |
| `/runs/:runId/brief` | **Decision brief** | `ClaimList` (type + support chips), `ScenarioComparisonChart` (intervals), `RobustnessBadge`, `ContradictionsPanel`, `AssumptionsAndTests`, `ExportButton` | P0 |
| `/runs/:runId/evidence` | Evidence explorer | `ClaimSourceGraph`, `SourceViewer` (highlighted span), `PersonaCard` with provenance | P1 |
| `/runs/:runId/personas/:personaId` | Persona detail + simulated interview | `IdentityCard`, `ResponseHistory`, `InterviewChat` (SYNTHETIC badge) | P1 |
| `/about` | Method, limitations, dataset attribution (BR-14) | static | P0 |

### State and integration rules

- **Server state lives only in Query.** The run view merges a REST snapshot (`GET /runs/{id}`) with SSE deltas, keyed by event `seq`.
- On reconnect, the client sends `Last-Event-ID`.
- MSW handlers and fixtures are generated from contract examples, plus a **recorded event stream fixture** (`contracts/fixtures/run_demo.events.jsonl`) so the run view is built before the backend exists.

### Error states

The UI renders from the error envelope `code` (06 §2). It never parses `message`.
- 401: re-auth.
- 403/404: not found.
- 409: stale state, refetch.
- 422: field errors.
- 429: retry-after.
- `RUN_FAILED_*`: a terminal card with a reason and "what you can do".

### Accessibility and responsiveness

- An ARIA live region announces node transitions.
- Charts have tabular alternatives.
- Colour is never the only signal: badges carry text.
- At 360 px, panels stack and the graph becomes a list.

### Design system

- Tokens: colour, spacing, type scale. Claim-type colours plus icons: EVIDENCE, SYNTHETIC, ASSUMPTION.
- Support-status chips.
- Mode badges (LIVE / REPLAY / DEGRADED / SYNTHETIC).
- Documented in Storybook (P1).

## 4. Backend (owner Pantha; `agents`, `llm` and `tools` owned by Samprity; `jobs` and `demo` owned by Sazid)

### Domain services

| Service | Responsibility | Transaction boundary |
|---|---|---|
| `StudyService` | CRUD, validation (BR-5, BR-9), source attach | Per request |
| `SourceService` | URL fetch (SSRF-guarded, 07 §6), PDF/text extraction, chunking, embedding enqueue | Per source; chunking is a `jobs` task |
| `RunService` | Create a run (plan phase), approve the plan, cancel, get the snapshot, list events | Run state transitions use optimistic `version` check |
| `BriefService` | Read the brief, claims, citations; export Markdown | Read-only after publish |
| `ReplayService` (module `demo`, Sazid) | Clone a completed run as `mode=REPLAY`; re-emit events with original relative timing | Read-only |
| `DemoService` (module `demo`, Sazid) | Seeded demo workspace (read-only for all signed-in users) | Seed script |

**Validation.** Pydantic v2 models derived from the contract. Bodies are size-limited, and text fields are sanitized (`bleach`/strip-tags) at the API edge.

**Errors.** Domain exceptions map to the envelope in 06 §2. Stack traces are never exposed, and hosted `/docs` is disabled in production (P8).

## 5. Run & job lifecycle

### Jobs table

`jobs(id, kind, run_id, payload, status, attempts, lease_until, idempotency_key)`.

- Workers claim jobs with `SELECT … FOR UPDATE SKIP LOCKED`, set `lease_until = now() + 60 s` and **heartbeat every 20 s**.
- An expired lease returns the job to `QUEUED` (this spec is retained from legacy A6).
- Max attempts is 3, with exponential backoff.

### Run state machine

The canonical state list is in 06 §4.

```
PLANNING → AWAITING_APPROVAL → QUEUED → RUNNING → VERIFYING → PUBLISHED
                                   ↘ CANCELLED | FAILED_* | BUDGET_EXCEEDED
```

### Idempotency and resume

1. Each graph step writes a `run_steps` row keyed `(run_id, step_key)`. `step_key` is deterministic, e.g. `panel:{scenario}:{persona_id}:{variant}`.
2. Before executing, a node checks for a completed step and reuses its stored output. A completed step is never re-run, so a resumed run makes no duplicate model calls (FR-12).
3. `POST /runs` and `POST /runs/{id}:approve` accept an `Idempotency-Key` header. Replays return the original response.

### Cancellation

- `POST /runs/{id}:cancel` sets `cancel_requested`.
- Nodes check it between steps. In-flight fan-out tasks are cancelled cooperatively.
- The run ends `CANCELLED`, and partial artifacts are kept.

### Concurrency limits

- 1 active run per workspace (P0).
- Panel fan-out uses a semaphore, set from provider RPM at C-00.
- The worker runs with `WORKER_CONCURRENCY` runs.

## 6. Key sequence — approve and run to brief

```mermaid
sequenceDiagram
  autonumber
  actor U as User (Web)
  participant API
  participant DB as Postgres
  participant W as Worker
  participant G as LangGraph StateGraph
  participant L as LLM Gateway
  U->>API: POST /studies/{id}/runs (Idempotency-Key)
  API->>DB: insert run(PLANNING), job(plan)
  W->>DB: claim job (SKIP LOCKED)
  W->>G: start workflow (run_id)
  G->>L: Planner (reasoning tier, schema=ResearchPlan)
  G->>DB: save plan, run=AWAITING_APPROVAL, event plan.ready
  Note over G: interrupt() checkpoints to PostgresSaver; worker releases the job (no idle process)
  U->>API: GET /runs/{id}/events (SSE)
  API-->>U: plan.ready
  U->>API: POST /runs/{id}:approve {plan edits}
  API->>DB: validate plan, run=QUEUED, job(resume)
  W->>G: resume Command(resume=approved plan), thread_id=run_id
  par evidence
    G->>DB: retrieve chunks (hybrid)
    G->>L: Evidence Analyst → claims w/ citations
  and panel
    G->>DB: select personas (deterministic)
    loop persona × scenario (Send fan-out, semaphore)
      G->>L: Persona Respondent (fresh context)
      G->>DB: run_step + response + event panel.progress
    end
  end
  G->>DB: stats + robustness (function node)
  G->>L: Critic (verify claims, contradictions)
  alt coverage gap and replans < 1
    G->>G: bounded replan
  end
  G->>L: Synthesizer → brief draft
  G->>DB: publish gate (BR-2/3/6) → run=PUBLISHED, event run.completed
  API-->>U: SSE run.completed → navigate to brief
```

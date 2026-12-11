# 07 — Engineering & Deployment

This file is the canonical source for the repository layout, ownership, workflow, CI/CD, environments, operations, cost policy and the security threat model.

## 1. Repository (new, single repo `bebshax-v2`)

```
bebshax-v2/
  contracts/                 # ADR-012
    openapi.yaml             # Pantha
    events.schema.json       # Samprity
    agent/*.schema.json      # Samprity
    fixtures/                # Samprity (golden event streams, sample briefs)
  apps/web/                  # Tayeb — React 19 + Vite, frontend cleanup/performance (ADR-011)
    src/{routes,features,components,lib/api,mocks}/
  services/core/             # Python 3.12, one package, two entrypoints (api, worker)
    bebshax/
      api/                   # Pantha — FastAPI routers, auth deps, error mapping
      domain/                # Pantha — studies, sources, runs state machine, brief, publish gate
      data/                  # Pantha — SQLAlchemy models, repositories, alembic/
      evidence/              # Pantha — ingest, chunking, FTS+vector hybrid search, SSRF-safe fetcher
      ml/                    # Pantha — persona pack, selector, stats, robustness
      agents/                # Samprity — LangGraph StateGraph, nodes/, prompts/, schemas bindings
      mcp/                   # Samprity — read-only MCP server over tools/registry (AI-13)
      tools/                 # Samprity — tool registry + adapters (impls call domain/ml/evidence)
      llm/                   # Samprity — model gateway, provider adapters, cache, budgets
      jobs/                  # Sazid — job queue, leases, worker loop (ADR-003)
      demo/                  # Sazid — replay engine, demo seed
      obs/                   # Sazid — OTel setup, logging, metrics helpers
    tests/{unit,integration,contract}/   # each owner tests their module
  evals/                     # Samprity (AI evals, ablation); Pantha (evals/selector/, evals/retrieval/)
  e2e/                       # Sazid — Playwright + API E2E, chaos, load (k6)
  infra/                     # Sazid — Dockerfiles, Cloud Run/Terraform-lite scripts, GitHub Actions
  docs/adr/                  # Sazid curates; authors own their ADRs
  Makefile, compose.yaml, .env.example   # Sazid
```

Allowed import directions are listed in 04 §2. `ml/` and `evidence/` must never import `agents/` or `llm/`; `tools/` is the only bridge between them. CI enforces these rules with `import-linter` (INF-02).

## 2. Workflow & quality gates

- **Branching.** Trunk-based on `main`. Feature branches are named `<owner>/<task-id>-slug`, and each PR should take less than about 400 changed lines where feasible.
- **Merge rules.** Squash-merge only. `main` stays deployable, so every merge auto-deploys to staging.
- **Ownership.** `CODEOWNERS` mirrors §1. PRs touching `contracts/` require the reviewers from ADR-012.
- **Review.** Every PR needs one reviewer, using the reviewer named in the 09 task table.
- **Required checks:**

| Check | Tooling |
|---|---|
| Lint and format | ruff, ruff-format, eslint, prettier |
| Types | mypy (strict on `domain/`, `tools/`, `llm/`), `tsc --noEmit` |
| Unit tests | pytest, vitest |
| Migrations | up and down tests |
| Import boundaries | `import-linter` |
| Contract checks | OpenAPI lint (spectral), schema validation of fixtures, generated-types drift, schemathesis against the API in CI |
| Secrets | gitleaks |
| Dependencies | `pip-audit` and `npm audit --omit=dev` (high or critical severity fails the build) |
| Eval smoke | FAKE mode, 3 golden scenarios |

- **ADRs.** ADR-001…014 live in 02. New decisions go in `docs/adr/NNN-title.md`, are reviewed by Sazid plus the affected owner, and are mirrored as one line into 02.
- **Definition of done:**
  - The acceptance criteria in 09 are met.
  - The owner's tests are written.
  - Contracts are untouched, or updated via the contract PR rule.
  - Telemetry spans are added for new nodes and tools.
  - Docs are updated where a spec changed.

## 3. CI/CD

```mermaid
flowchart LR
  PR[PR opened] --> CHK[Required checks]
  CHK -->|merge| BUILD[Build images: core, web]
  BUILD --> STG[Deploy staging: migrate job → api → worker → web]
  STG --> SMOKE[Post-deploy smoke: /readyz, FAKE run E2E, SSE resume]
  SMOKE -->|tag vX.Y.Z + manual approval| PROD[Deploy prod same digest]
  PROD --> VERIFY[Prod smoke: /readyz, REPLAY run, auth login]
  VERIFY -->|fail| RB[Rollback: shift traffic to previous revision]
```

- Images are built once and promoted by digest; there are no per-environment rebuilds.
- Migrations run before the new revision receives traffic. They must be expand-then-contract so the previous revision stays compatible and rollback is safe.
- Rollback means moving Cloud Run traffic back to the previous revision; the web app rolls back through the previous Firebase Hosting release. Rollback is rehearsed once before M5 (INF-10).

## 4. Environments

| Env | Topology | Data | LLM mode |
|---|---|---|---|
| Local | `compose.yaml`: Postgres 16 + pgvector, api, worker, web (Vite), optional Ollama | Seeded demo workspace + a small persona pack | FAKE by default; LIVE with a personal key; LOCAL via Ollama |
| Staging | Cloud Run `api` + `worker` (min 0), Cloud SQL or Neon (ADR-004), Firebase Hosting preview channel | Seeded; reset nightly | LIVE (low budget) + FAKE for E2E |
| Production (demo) | Cloud Run `api` (min 1 during demo window), `worker` (min 1, CPU always-on), Cloud SQL, Firebase Hosting | Demo workspace + judge sign-ups | LIVE with fallback; REPLAY available |

```mermaid
flowchart TB
  U[Browser] --> FH[Firebase Hosting: web SPA]
  U -->|Bearer token| API[Cloud Run: api FastAPI]
  FH -.-> API
  API --> SQL[(Cloud SQL Postgres 16 + pgvector)]
  W[Cloud Run: worker LangGraph] --> SQL
  W --> GEM[Gemini API]
  W --> SEC[Secondary provider via LiteLLM]
  W --> SRCH[Search API]
  API --> FA[Firebase Auth JWKS]
  API & W --> OT[Cloud Trace / Logging]
  SM[Secret Manager] --> API & W
  GCS[(Cloud Storage: persona pack, uploads)] --> API & W
```

## 5. Operations

- **Configuration and secrets.**
  - Settings are a pydantic-settings class with a typed schema. `.env.example` lists every key; values come from Secret Manager in cloud environments.
  - Each environment has exactly one key per provider (ADR-002: no rotation pools).
  - Keys are never sent to the browser or written to logs, and gitleaks runs in CI.
- **Health checks.**
  - `/healthz` is process liveness.
  - `/readyz` checks DB connectivity, that the Alembic head equals the expected revision, that the persona pack manifest is loaded, and that the worker heartbeat is less than 60 s old (lesson P7: readiness must reflect real dependencies).
- **Monitoring.** OTel traces cover each request, run, node, tool and model call (ADR-009). There are Cloud Monitoring alerts for:
  - 5xx rate above 2% over 5 min
  - Job queue age over 2 min
  - Provider failure rate over 20% over 10 min
  - Daily spend estimate above budget

  An admin-only "Ops" panel (P1, FE-04 extension) reads `model_call` aggregates.
- **Backups and restore.** Cloud SQL automated daily backups plus point-in-time recovery (or the Neon branch history equivalent). Persona pack artifacts are versioned in GCS. A restore drill runs once (INF-10).
- **Scaling.** Single region. API instances are 1–3. Worker concurrency is bounded by job leases (default 2 runs per instance), and per-run fan-out concurrency is bounded by the gateway semaphore (05 §8). No Redis, Kubernetes or message bus (ADR-003).
- **Venue fallback (26 Dec, INF-11, Sazid; R7).** The demo laptop runs the full stack under `compose.yaml` (local Postgres with the demo seed and both persona packs, api, worker, web, and Ollama with the chosen open-weight model pre-pulled), plus a mobile-hotspot path to the cloud deployment. Order of fallback:
  1. Cloud LIVE.
  2. Laptop LIVE with Gemini over the hotspot.
  3. Laptop `LOCAL` (Ollama; badged `degraded`).
  4. Labelled REPLAY.
  5. The submitted video.

  Each step is rehearsed in EV-06. The presenter says aloud which mode is running (AI Usage 6).
- **Cost policy.** No prices are asserted here. At C-00, Sazid records the current verified pricing and free-tier quotas for the chosen Gemini tiers, the secondary provider, the search API, Cloud Run, Cloud SQL or Neon, and Firebase in `docs/costs.md`, with source URLs and the access date.
  - Enforcement is per-run budgets (calls and tokens) plus a daily project cap in the gateway.
  - Target: one demo run stays within the free or credit allowance. If it can't, the panel size or variants are reduced; the evaluation is never skipped.

## 6. Security & threat model

### Trust boundaries

1. Browser ↔ API: untrusted input, authenticated.
2. API/worker ↔ Postgres: trusted.
3. Worker ↔ LLM providers: data leaves our boundary.
4. Worker ↔ the open web (URL fetch and search): hostile content.
5. LLM output → our state: untrusted until schema-validated.

| Threat | Control | Verified by |
|---|---|---|
| IDOR / cross-tenant access (legacy P3) | Every query is scoped by `workspace_id` from the authenticated principal; a repository helper makes unscoped queries impossible; 404 on mismatch | EV-07 matrix test across all endpoints × two users |
| Broken auth | Firebase ID token verified (issuer, audience, expiry, signature) against cached JWKS. No demo bypass header: the demo uses a real read-only DEMO workspace (ADR-006). | EV-07 |
| SSRF via URL sources | Fetcher allows http/https only and ports 80/443. It resolves DNS and blocks private, loopback, link-local and metadata ranges (including IPv6 and redirects re-checked per hop), with max 3 redirects, a 10 s timeout and a 5 MB cap. Content types are limited to html, pdf and text. | EV-07 SSRF suite (`169.254.169.254`, `localhost`, DNS-rebinding fixture) |
| Prompt injection from sources or uploads | Source text is wrapped as quoted data in delimited blocks with an instruction hierarchy. Tools are allow-listed per node and nodes have no side-effecting tools (05 S1–S3). Outputs are schema-validated and citations are resolved against stored chunks, so injected "facts" without a valid span fail. | Golden adversarial E-cases (08 §4) |
| Harmful or prohibited studies (BR-7) | Guard node plus a deterministic keyword prefilter → `FAILED_POLICY` | Golden policy cases E11–E13 |
| Synthetic content misrepresented as real | SYNTHETIC labels are enforced by the publish gate. Exports carry a disclaimer and attribution (BR-1, BR-14). | EV-04 |
| Cost abuse / DoS | Per-user rate limits: 5 runs/hour, 60 interview turns/hour, 120 req/min general. One active run per workspace. Upload size caps. Per-run and daily budgets. | EV-05, EV-07 |
| Secrets leakage | Secret Manager, gitleaks, log redaction of `Authorization` and keys, no keys in the client bundle | CI + EV-07 |
| PII in sources | Uploads are stored per workspace with retention (06 §2). Logs store hashes and IDs, never source text. Model calls send only the necessary chunks. | Review checklist |
| Supply chain | Pinned lockfiles, `pip-audit`, `npm audit`, Dependabot weekly, minimal base images (distroless or slim, non-root) | CI |
| XSS via rendered model text | Markdown is rendered with a sanitizer (no raw HTML) and a CSP set on Firebase Hosting | FE-11 test + EV-07 |

### Data handling

- Provider data-use terms are checked at C-00. Use paid or API terms that exclude training on inputs where available, and record the result in `docs/costs.md`.
- The About page discloses which providers process study data.

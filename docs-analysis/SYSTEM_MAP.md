# BebshaX system map

This audit covers all six files under `docs/`: [Architecture](../docs/ARCHITECTURE.md), [Data and API](../docs/DATA_AND_API.md), [ADR 0001](../docs/adr/0001-prefixed-resource-ids.md), and the engineering conventions for [domain language](../docs/agents/domain.md), [local issues](../docs/agents/issue-tracker.md), and [triage](../docs/agents/triage-labels.md). API and data detail comes from the linked planning specifications. The [interface guideline](../design/GUIDELINE.md) governs UI. The checked-in schemas govern event and agent payloads. See [coverage](COVERAGE.md) for routes and [conflicts](CONFLICTS.md) for unresolved contracts.

## Stack and checkout

| Area | Present in this checkout | Target |
| --- | --- | --- |
| Web | Design guideline, planning, and contract fixtures | React, TypeScript, Tailwind, shadcn/ui, Recharts, React Flow, Router, EN/Bangla catalog, and shared `mocks/`. The approved extras are zod, TanStack Query, MSW and Vitest. Feature hooks consume API interfaces shared by mock and live adapters. |
| API and worker | Python workflow, registry, injected ports, in-memory implementations and gateway | FastAPI and Pydantic at the edge, a separate worker in the same modular monolith, LangGraph 1.x with PostgresSaver, Firebase Auth and Hosting, two Cloud Run processes. |
| Storage | Contract fixtures and test stores | Postgres 16 with pgvector and text search for evidence, SQL jobs and checkpoints, object storage for uploads, persona packs and exports. |
| Providers | Gateway, Gemini, secondary via LiteLLM, Ollama and FAKE adapters | Gateway validates structured outputs and handles budgets, call records, throttling, backoff, circuit breaking and policy-controlled failover. Evidence enters through scoped tools. |

`services/core/bebshax/` holds agents, prompts, tools and LLM gateway code, with unit tests under `services/core/tests/`. `contracts/` contains event, agent and tool schemas, deterministic fixtures and their validator. `evals/` and `spikes/` contain evaluation cases and experiments. `planning/` contains the product, implementation and rollout specifications. `docs/`, `design/`, `docs-analysis/`, and `handoffs/` contain normative docs, design, this audit and phase records. `.scratch/` is the local Markdown issue tracker. The checkout has no web app manifest, `mocks/` directory or `contracts/openapi.yaml`. [Workflow implementation](../services/core/bebshax/agents/README.md) · [Gateway](../services/core/bebshax/llm/README.md)

## Services and records

| Boundary | Responsibilities and relationships |
| --- | --- |
| Principal and Workspace | Firebase UID maps uniquely to a User. A User owns Workspaces. A PERSONAL Workspace owns many Studies. DEMO is seeded and read-only. Workspace scope is denormalized onto Run-scoped records for scoped reads and writes. |
| StudyService | Per-request Study CRUD and validation. A Study owns 1–3 ordered Scenarios, unique by position and case-insensitive label, and may own many Sources and Runs. Study title ≤120, decision question 15–500, context ≤4,000, market ages 18–95, and HTML input stripped. Track its edit `version`. |
| SourceService | Accept URL or file, fetch and extract in jobs, hash and dedupe by Study, chunk and index. Source kinds `URL/FILE/SEARCH`, states `PENDING/READY/FAILED`. A Source owns ordered Source Chunks with exact character offsets, full-text search and vector index. |
| RunService and worker | Snapshot, plan, approval, cancellation, event stream and job scheduling. The Run carries mode, seed, plan/version, budget/usage, degraded/failure and cancellation flags, and optional replay origin. Owns Run Steps, Run Events, Jobs and metered Model Calls. Run Step key is `(run_id, step_key)`. Event key is `(run_id, seq)`. API idempotency key is scoped by Workspace and expires after 24 h. |
| Persona selection and panel tools | A pinned, attributed Persona Pack supplies Panel Members with immutable cards, rank, selection metadata and field provenance `OBSERVED/INFERRED/SYNTHETIC`. Responses relate Run, Panel Member, Scenario, question and Variant (`BASE/PARAPHRASE/REORDER/ALT_MODEL`). Panel Stats carry a question, optional Scenario, Variant and kind `DIST/CI/DELTA/DIVERSITY`. |
| Verification and BriefService | A Run owns Claims, paired Contradictions and at most one immutable published Brief. A Claim owns Citations. Each Citation targets one Source Chunk, Panel Stat or Panel Response. Brief sections reference verified Claim IDs and include disclosures and a validation plan. BriefService serves published JSON, Claims, resolved Citations and Markdown. |
| Interviews | A published Run and Panel Member can be associated with an Interview and ordered synthetic Interview Turns. Proposed P1 probes include a drift check. |
| DemoService and ReplayService | Seed the read-only DEMO Workspace. Create a new `REPLAY` Run from a terminal Run and emit recorded artifacts/events without model calls. Replays are read-only after creation. |

ADR 0001 requires server-generated typed IDs with a sortable alphanumeric suffix, for example `ws_`, `usr_`, `std_`, `scn_`, `src_`, `chk_`, `run_`, `per_`, `st_`, `clm_`, `cit_`, `brf_`, and `int_`. A Study delete cascades to Run-scoped data. The data plan keeps Runs, Briefs and Claims with the Study, Sources and Run Events for 30 days, Model Calls for 90 days, and graph checkpoints for seven days after terminal state. Source retention wording differs across planning docs. [Entity and API specification](../planning/06_CONTRACTS_AND_DATA.md) · [ADR](../docs/adr/0001-prefixed-resource-ids.md)

## Access and authentication

| Operation | Visitor | Founder | Judge in DEMO |
| --- | --- | --- | --- |
| Landing and methodology pages | Read | Read | Read |
| Study, Run, Brief, Evidence, Persona | Sign-in required | Read own Workspace and signed-in DEMO | Read seeded DEMO |
| Study and Source mutations | — | Own writable Workspace | — |
| Create Run, edit/approve plan, cancel, create replay | — | Own writable Workspace and eligible Run | — |
| View/download published artifacts | — | Authorized Workspace | Authorized DEMO |
| Start Interview or submit turn (P1) | — | Authorized writable Workspace, published Run | — |

Firebase issues an ID token, sent as `Authorization: Bearer <token>`. The API verifies issuer, audience, expiry and signature against cached JWKS. `GET /v1/me` resolves identity and Workspace choices. Judge is the read-only Demo experience. The contract describes DEMO as readable by any signed-in user and supplies no distinct Judge token claim. Every lookup applies Workspace scope before returning data, with `404 NOT_FOUND` for both missing and out-of-scope resources, `401 UNAUTHENTICATED` for invalid or missing authentication, and `403 READ_ONLY_WORKSPACE` for writes to authorized DEMO. Registry tools receive Workspace and Run scoping from the runtime. [Architecture](../docs/ARCHITECTURE.md) · [Auth and operations](../planning/07_ENGINEERING_AND_DEPLOYMENT.md#6-security--threat-model)

## Study and Run lifecycle

A Study is created, edited, reused for Runs, and eventually deleted. The documents give it an edit version and no Study status enum. One Workspace may have one active Run, including a Run awaiting approval.

| Run state | Meaning |
| --- | --- |
| `PLANNING` | Guard validates Study and policy. Planner drafts the Research Plan. |
| `AWAITING_APPROVAL` | Checkpoint and release the worker lease. Founder reviews or edits the plan. Agent design specifies a 24 h approval timeout into `CANCELLED`. |
| `QUEUED` | Approval accepted and execution job ready. |
| `RUNNING` | Approved evidence, panel and statistics work runs. |
| `VERIFYING` | Critic, optional additional evidence pass, synthesis and Publish Gate. |
| `PUBLISHED` | Terminal. Verified immutable Brief is readable. |
| `CANCELLED`, `BUDGET_EXCEEDED` | Terminal. Preserve partial artifacts. Cancellation is cooperative and budget exhaustion stops work. |
| `FAILED_POLICY`, `FAILED_VALIDATION`, `FAILED_LLM_OUTPUT`, `FAILED_PROVIDER`, `FAILED_INSUFFICIENT_DATA`, `FAILED_INTERNAL` | Terminal. Policy refusal, validation failure, bad model output, provider failure, insufficient valid inputs or internal failure respectively. |

`LIVE`, `LOCAL`, `FAKE` and `REPLAY` are modes. `degraded` is an independent flag, including allowed provider failover or the planned local fallback. Partial artifacts do not imply a Brief exists. Jobs use a 60 s lease, a heartbeat every 20 s and up to three attempts with backoff. Expired leases return to the job queue. Graph threads key on Run ID and completed deterministic Run Steps are reused on resume. [Run state contract](../planning/06_CONTRACTS_AND_DATA.md#5-run-states--event-schema) · [Worker proposal](../planning/04_SYSTEM_ARCHITECTURE.md#5-run--job-lifecycle)

## Asynchronous pipeline

1. **Guard and plan.** Validate Study, sanitize inputs and apply BR-7 policy before spending on the panel. Fixed policy categories cover clinical efficacy, credit/insurance eligibility, political persuasion or polling, individual targeting and minors as respondents. The Plan includes 1–6 hypotheses, 1–8 questions, panel size 8–60, minimum persona count, facets, ≤8 evidence queries, ≤3 probes, sensitivity variants and a server-computed calls/tokens estimate. Questions use `LIKERT5`, `CHOICE`, or `OPEN`. Semantic validation covers unique IDs, valid references, ordered age bounds and valid choice options. Planner gets up to two repairs. Approval validates edits, policy and the current version.
2. **Gather evidence.** Fetch and index attached Sources, then search scoped passages after approval in parallel with selecting the Panel. The implemented analyst allows at most six searches and three decisions on a pass, dedupes queries, and extracts atomic EVIDENCE drafts from up to 16 passages with Source Chunk citations. Retrieved content is untrusted data. Tool arguments and event summaries omit secrets and model reasoning.
3. **Query synthetic personas.** Select eligible, distinct Panel Members with field provenance. Use independent fresh calls per member × Scenario × Variant, with derived seeds. Validate one answer per question and identity fidelity. After one failed repair, record the invalid response and count it. If too few cards are available, selection abstains. Zero valid responses yields `FAILED_INSUFFICIENT_DATA`.
4. **Compute intervals and robustness.** Aggregate distributions and seed a 2,000-resample bootstrap for 95% intervals. Use paired resampling for scenario deltas. Summarize open answers with counts and cited quotes. Report N, seed, robustness and limits. The planned verdict is `STABLE` if direction holds across variants and the base interval excludes zero, `FRAGILE` if direction flips, `INCONCLUSIVE` otherwise. Run optional variants only when enabled and affordable, with an explicit `robustness.skipped` event when skipped.
5. **Verify and publish.** Resolve citations and check figures before Critic entailment and contradiction review. One distinct, budgeted evidence pass may fill a coverage gap using up to three new queries. The implemented loop returns to the Critic without a second panel pass. Synthesize from verified records, run the deterministic Publish Gate, persist the immutable Brief and emit publication and terminal events. Zero valid panel responses or an empty evidence-and-panel result cannot publish. The backend publishes after verification following founder approval of the plan. [AI workflow specification](../planning/05_AI_ML_ARCHITECTURE.md) · [Implemented workflow](../services/core/bebshax/agents/README.md)

## Claim schema and verification

| Layer | Fields and rules |
| --- | --- |
| Draft | Required `ref` (`c1` etc.), `type`, `section`, `text` (5–600 characters), `citations` (≤6), optional `hypothesis_id`. Each draft Citation has `target_kind`, `target_id` and optional schema `quote`. The verifier requires an exact quote for `CHUNK`. |
| Persisted | `id`, `run_id`, `type: EVIDENCE/SYNTHETIC/ASSUMPTION`, `section`, `text`, `support: SUPPORTED/PARTIAL/UNSUPPORTED/CONTRADICTED`, nullable `robustness: STABLE/FRAGILE/INCONCLUSIVE`, producer `node`. Citation adds its own ID, Claim ID, quote and character offsets. |
| Sections | `SUMMARY`, `EVIDENCE`, `PANEL`, `ROBUSTNESS`, `CONTRADICTIONS`, `ASSUMPTIONS`, `VALIDATION_PLAN`, `LIMITATIONS`. Omit empty sections. |
| EVIDENCE | At least one resolving `CHUNK`. Exact sourced quotes and numbers, scoped targets, source attribution. A failed deterministic check makes the Claim unsupported. |
| SYNTHETIC | `PANEL_STAT` or `RESPONSE` provenance. Numeric statements must match the stored statistic. Display the simulation and any proxy disclosure. |
| ASSUMPTION and Alarm | Identify supplied or inferred content. Alarm is a UI stamp for a limitation, contradiction or verification failure. Link the underlying provenance. |
| Publish Gate | The Critic cannot upgrade a deterministic failure. Withhold unsupported and contradicted items from findings and surface them in assumptions/gaps or contradictions. Provide real-world tests for partial, fragile and withheld Claims. An illegible Critic verdict fails safe. The Synthesizer may only use existing Claim IDs and must obey type/section and numerical rules. |

[Claim draft schema](../contracts/agent/claim_draft.schema.json) · [Product rules BR-1–BR-16](../planning/03_PRODUCT_SPEC.md#5-acceptance--business-rules)

## HTTP, events and limits

- **HTTP.** Planned `/v1`, JSON snake_case, RFC 3339 timestamps. Lists accept `limit=1..100` and opaque `cursor`, sorted by descending `(created_at,id)`, returning `{items,next_cursor}` with null marking the last page. Run creation, approval, cancellation and replay require a UUID `Idempotency-Key`. Study edits use `If-Match` and approval includes `plan_version`. Exact Run precondition behavior needs OpenAPI confirmation.
- **SSE.** Load the snapshot first. Subscribe after `last_seq`, apply in order, dedupe by `id = run_id:seq`, resume by `Last-Event-ID` or `after_seq`. The server plan sends `: hb` every 15 s. Schema v1 envelope requires `schema_version,id,run_id,seq,ts,mode,type,node,payload`. Version-1 clients tolerate unknown event types and neutralize unknown enums. Replays reproduce event payloads with the replay envelope and optional playback speed.
- **Errors.** The envelope is `{error:{code,message,details,request_id,retry_after_s}}`. Localize from `code`; field details include the field and validation issue. Codes: 401 `UNAUTHENTICATED`; 403 `READ_ONLY_WORKSPACE`; 404 `NOT_FOUND`; 409 `VERSION_CONFLICT/INVALID_STATE/ACTIVE_RUN_EXISTS`; 413 `PAYLOAD_TOO_LARGE`; 422 `VALIDATION_FAILED/POLICY_REFUSED/SOURCE_FETCH_BLOCKED`; 429 `RATE_LIMITED`; 500 `INTERNAL`; 503 `UNAVAILABLE`. Refetch on stale versions. Show async terminal Run failures from the snapshot and events. Gateway failures are a separate taxonomy: `RATE_LIMIT,QUOTA,TIMEOUT,SERVER,AUTH,INVALID_OUTPUT,SAFETY_BLOCK,CONTEXT_LENGTH`.
- **Limits.** The operations plan sets 5 Runs/hour, 60 Interview Turns/hour and 120 general requests/minute per user. 429 provides `Retry-After`. File uploads are capped at 10 MB (PDF/TXT/MD). URL fetches have a separate 5 MB cap and 10 s timeout. Model limits include per-Run calls, tokens and wall clock, daily project caps, and per-provider concurrency and RPM configured from verified quotas. Concrete default Run budgets and provider quotas remain configuration decisions. [API details](../planning/06_CONTRACTS_AND_DATA.md#3-api-conventions) · [Operations limits](../planning/07_ENGINEERING_AND_DEPLOYMENT.md)

## English and Bangla

The UI catalog covers chrome, controls, accessible names, state and error messages, Claim stamps, methodology, simulated panel/proxy copy, and `Prototype data`, replay and degraded disclosures. Study input, Research Plan copy, open persona answers, Interview Turns and Brief text support `en` and `bn`. IDs, enums, Likert values and numerical calculations stay language-neutral. The brief writer documents a ≥90% Bengali-script gate for Bangla briefs. Use Bengali editorial/UI fonts with the guideline’s added 0.1 line-height, tabular numerals, localized dates and measurements, and structured event data for progress. Fixture node summaries are English. Production event-summary localization and Study locale persistence need contract decisions. Preserve exact quoted source text and offsets for verification. Show Nemotron pack attribution and modification notice on About and in exports. [Language and disclosures](../planning/05_AI_ML_ARCHITECTURE.md) · [Interface guideline](../design/GUIDELINE.md)

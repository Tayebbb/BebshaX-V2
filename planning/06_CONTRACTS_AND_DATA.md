# 06 — Contracts & Data

This file is the canonical source for the data model, API surface, event schema, error and pagination formats, and provenance. The concrete files live in the code repository under `contracts/`: `openapi.yaml` (Pantha), and `events.schema.json` plus `agent/*.schema.json` (Samprity). Their ownership is set by ADR-012. This document is the planning-level specification those files must implement.

## 1. Entity-relationship model

```mermaid
erDiagram
  USER ||--o{ WORKSPACE : owns
  WORKSPACE ||--o{ STUDY : contains
  STUDY ||--|{ SCENARIO : "1..3"
  STUDY ||--o{ SOURCE : has
  SOURCE ||--o{ SOURCE_CHUNK : "split into"
  STUDY ||--o{ RUN : "executed as"
  RUN ||--o{ RUN_STEP : records
  RUN ||--o{ RUN_EVENT : streams
  RUN ||--o{ JOB : schedules
  RUN ||--o{ MODEL_CALL : meters
  PERSONA_PACK ||--o{ PANEL_MEMBER : "selected from"
  RUN ||--o{ PANEL_MEMBER : panel
  RUN ||--o{ PANEL_RESPONSE : collects
  SCENARIO ||--o{ PANEL_RESPONSE : under
  RUN ||--o{ PANEL_STAT : computes
  RUN ||--o{ CLAIM : asserts
  CLAIM ||--o{ CITATION : "supported by"
  CITATION }o--o| SOURCE_CHUNK : "chunk target"
  CITATION }o--o| PANEL_STAT : "stat target"
  RUN ||--o{ CONTRADICTION : flags
  RUN ||--o{ INTERVIEW : conducts
  INTERVIEW ||--o{ INTERVIEW_TURN : has
  RUN ||--o| BRIEF : publishes
  RUN |o--o| RUN : "replayed_from"
```

## 2. Entities, constraints and indexes

Shared conventions:
- Domain IDs are server-generated, type-prefixed sortable strings per [ADR 0001](../docs/adr/0001-prefixed-resource-ids.md).
- Every table carries `created_at timestamptz`.
- `workspace_id` is denormalized onto every run-scoped table. This lets authorization filter in a single predicate, and Postgres RLS can be added later.

| Entity | Key columns | Constraints / indexes |
|---|---|---|
| `user` | `id`, `firebase_uid`, `email` | unique(`firebase_uid`) |
| `workspace` | `id`, `owner_user_id`, `kind` PERSONAL\|DEMO, `name` | idx(`owner_user_id`); a DEMO workspace is readable by any signed-in user and writable by none |
| `study` | `id`, `workspace_id`, `title` (≤120), `decision_question` (15–500), `context` (≤4000), `market` jsonb {region, age_min, age_max, occupation_keywords[]}, `version` int | idx(`workspace_id`, `created_at` desc); check age 18–95 (BR-8) |
| `scenario` | `id`, `study_id`, `position` 1..3, `label`, `description` | unique(`study_id`, `position`); unique(`study_id`, lower(`label`)) (L17-5) |
| `source` | `id`, `workspace_id`, `study_id`, `kind` URL\|FILE\|SEARCH, `uri`, `title`, `content_hash`, `status` PENDING\|READY\|FAILED, `bytes`, `fetched_at` | unique(`study_id`, `content_hash`) |
| `source_chunk` | `id`, `source_id`, `workspace_id`, `ordinal`, `text`, `char_start`, `char_end`, `tsv` tsvector, `embedding` vector(D) | GIN(`tsv`); add the nullable embedding column and HNSW index in a follow-up revision when C-00 confirms D |
| `run` | `id`, `study_id`, `workspace_id`, `mode` LIVE\|LOCAL\|FAKE\|REPLAY, `status` (§4), `seed`, `plan` jsonb, `plan_version`, `budget` jsonb, `usage` jsonb, `degraded` bool, `failure` jsonb, `cancel_requested` bool, `replayed_from_run_id`, `version`, `event_seq` bigint | idx(`study_id`, `created_at` desc); partial unique(`workspace_id`) WHERE status IN active states (1 active run per workspace) |
| `run_step` | PK(`run_id`, `step_key`), `node`, `status`, `attempt`, `output` jsonb, `started_at`, `finished_at` | Idempotency anchor (04 §5) |
| `run_event` | PK(`run_id`, `seq` bigint), `type`, `ts`, `payload` jsonb | `seq` is assigned in the inserting transaction from `run.event_seq` |
| `api_idempotency` | PK(`workspace_id`, `key`), `endpoint`, `response_status`, `response_body`, `expires_at` | TTL 24 h |
| `persona_pack` | `id`, `version`, `dataset_revision`, `manifest` jsonb, `uri`, `active` | partial unique(`active`) WHERE active |
| `panel_member` | PK(`run_id`, `persona_id`), `pack_id`, `rank`, `score`, `card` jsonb (an immutable snapshot with field provenance), `selection_meta` jsonb | — |
| `panel_response` | `id`, `run_id`, `persona_id`, `scenario_id`, `question_id`, `variant` BASE\|PARAPHRASE\|REORDER\|ALT_MODEL, `answer` jsonb, `valid` bool, `model_call_id` | unique(`run_id`, `persona_id`, `scenario_id`, `question_id`, `variant`) |
| `panel_stat` | `id`, `run_id`, `question_id`, `scenario_id` null, `variant`, `kind` DIST\|CI\|DELTA\|DIVERSITY, `value` jsonb | idx(`run_id`, `question_id`) |
| `claim` | `id`, `run_id`, `type` EVIDENCE\|SYNTHETIC\|ASSUMPTION, `section`, `text`, `support` SUPPORTED\|PARTIAL\|UNSUPPORTED\|CONTRADICTED, `robustness` STABLE\|FRAGILE\|INCONCLUSIVE\|null, `node` | idx(`run_id`, `section`) |
| `citation` | `id`, `claim_id`, `target_kind` CHUNK\|PANEL_STAT\|RESPONSE, `target_id`, `quote`, `char_start`, `char_end` | FK-validated by the resolver; a dangling target makes the claim UNSUPPORTED (BR-2) |
| `contradiction` | `id`, `run_id`, `claim_a_id`, `claim_b_id`, `explanation` | — |
| `interview` / `interview_turn` | `id`, `run_id`, `persona_id`, `probe` / `interview_id`, `ordinal`, `role`, `text`, `drift_flag`, `model_call_id` | unique(`interview_id`, `ordinal`) |
| `brief` | `id`, `run_id` unique, `sections` jsonb (lists of claim IDs + rendered text), `disclaimer`, `published_at` | Immutable after publish |
| `model_call` | `id`, `run_id`, `step_key`, `provider`, `model`, `prompt_id`, `tokens_in`, `tokens_out`, `latency_ms`, `status`, `failure_kind`, `cache_hit`, `degraded`, `est_cost_micros` | idx(`run_id`); idx(`created_at`) |

### Migrations

- Alembic starts from a single fresh baseline (`0001_baseline`). None of the 36 legacy migrations carry over (01 §4).
- INF-05 owns `jobs` and `jobs_schema_migrations` through its [SQL migration runner](../services/core/bebshax/jobs/migrate.py). Keep both tables outside the application models and Alembic's autogenerate scope. The queue has an internal UUID job ID and a nullable text `run_id` without a foreign key. Queue deduplication uses a globally unique job key, while API idempotency stores responses by workspace and key.
- Every migration must be reversible and is tested up and down in CI (INF-02).
- Migrations run as a Cloud Run Job built from the release image (lesson P8).

### Retention (NFR-8)

| Data | Default retention |
|---|---|
| Sources and chunks | 30 days |
| Runs, briefs and claims | Kept with the study |
| `model_call` rows | 90 days |
| `run_event` rows | 30 days |
| Idempotency keys | 24 h |

Deleting a study cascades to all of its run-scoped data.

## 3. API conventions

- **Base path and auth.** Everything lives under `/v1`. Every request sends `Authorization: Bearer <Firebase ID token>`. The API returns **404, never 403, for resources in another workspace** so that existence is not leaked (this follows the legacy IDOR lessons, P3).
- **Content type.** JSON with snake_case fields and RFC 3339 timestamps.
- **Pagination.** Lists use cursors: `?limit=1..100&cursor=<opaque>`, and responses look like `{ "items": [...], "next_cursor": "..." | null }`. Ordering is `(created_at desc, id desc)`.
- **Idempotency.** `Idempotency-Key` (a UUID) is required on `POST …/runs`, `:approve`, `:cancel` and `:replay`.
- **Optimistic concurrency.** Mutating study and run state requires `If-Match: <version>`. A stale version returns 409 `VERSION_CONFLICT`.
- **Rate limits.** Exceeding a limit returns 429 with a `Retry-After` header (07 §6).
- **Error envelope.** Every error response uses this shape:

```json
{ "error": { "code": "VALIDATION_FAILED", "message": "Decision question is required.",
  "details": [{ "field": "decision_question", "issue": "too_short", "min": 15 }],
  "request_id": "01JH…", "retry_after_s": null } }
```

Error codes:

| Code | Status |
|---|---|
| `UNAUTHENTICATED` | 401 |
| `NOT_FOUND` | 404 |
| `VALIDATION_FAILED` | 422 |
| `POLICY_REFUSED` | 422 (BR-7) |
| `VERSION_CONFLICT` | 409 |
| `INVALID_STATE` | 409 |
| `ACTIVE_RUN_EXISTS` | 409 |
| `READ_ONLY_WORKSPACE` | 403 |
| `RATE_LIMITED` | 429 |
| `PAYLOAD_TOO_LARGE` | 413 |
| `SOURCE_FETCH_BLOCKED` | 422 |
| `INTERNAL` | 500 |
| `UNAVAILABLE` | 503 |

## 4. Endpoints (planning-level OpenAPI summary)

| Method & path | Purpose | Request → Response | Pri |
|---|---|---|---|
| `GET /v1/me` | Current user + workspaces | → `{user, workspaces[]}` | P0 |
| `GET /v1/workspaces/{ws}/studies` | List studies | cursor → `Page<StudySummary>` | P0 |
| `POST /v1/workspaces/{ws}/studies` | Create study | `StudyCreate` → 201 `Study` | P0 |
| `GET/PATCH/DELETE /v1/studies/{id}` | Read/update/delete (cascade) | `StudyPatch` + If-Match → `Study` / 204 | P0 |
| `POST /v1/studies/{id}/sources` | Add a URL (`{kind:"URL",uri}`) or upload (multipart, ≤ 10 MB, pdf/txt/md) | → 202 `Source` (PENDING) | P0 |
| `GET /v1/studies/{id}/sources` / `DELETE /v1/sources/{id}` | List/remove sources | — | P0 |
| `GET /v1/sources/{id}/chunks/{chunk_id}` | Chunk text + offsets (for citation viewer) | → `SourceChunk` | P0 |
| `POST /v1/studies/{id}/runs` | Start a run (planning phase) | `{mode?: "LIVE", seed?: int, budget?: BudgetOverride}` → 202 `Run` | P0 |
| `GET /v1/studies/{id}/runs` | List runs | cursor → `Page<RunSummary>` | P0 |
| `GET /v1/runs/{id}` | Snapshot: status, plan, usage, node states, `last_seq` | → `Run` | P0 |
| `POST /v1/runs/{id}:approve` | Approve (optionally edited) plan | `{plan: ResearchPlan, plan_version}` → 202 `Run` | P0 |
| `POST /v1/runs/{id}:cancel` | Request cancel | → 202 `Run` | P0 |
| `POST /v1/runs/{id}:replay` | Create a REPLAY copy of a terminal run | → 201 `Run{mode:"REPLAY"}` | P0 |
| `GET /v1/runs/{id}/events` | **SSE** stream; `Last-Event-ID` or `?after_seq=` | → `text/event-stream` of `RunEvent` | P0 |
| `GET /v1/runs/{id}/brief` / `…/brief.md` | Published brief / Markdown export | → `Brief` / `text/markdown` | P0 |
| `GET /v1/runs/{id}/claims` / `GET /v1/claims/{id}` | Claims; claim with resolved citations | → `Page<Claim>` / `ClaimDetail` | P0 |
| `GET /v1/runs/{id}/panel` | Panel members (cards with provenance) | → `Page<PanelMember>` | P0 |
| `GET /v1/runs/{id}/panel/stats` | All stats + robustness | → `PanelStats` | P0 |
| `GET /v1/runs/{id}/panel/responses` | Responses filterable by `persona_id`, `scenario_id`, `variant` | → `Page<PanelResponse>` | P0 |
| `POST /v1/runs/{id}/personas/{pid}/interviews` | Start a simulated interview (published runs only) | `{probe}` → 201 `Interview` | P1 |
| `POST /v1/interviews/{iid}/turns` | Ask a question; synchronous reply | `{text}` → 200 `InterviewTurn` (SYNTHETIC) | P1 |
| `GET /v1/about` | Method, limitations, dataset attribution | → `About` | P0 |
| `GET /healthz` / `GET /readyz` | Liveness includes worker state. Readiness currently checks DB connectivity and the jobs migration version. Application readiness targets also include Alembic head and the persona pack manifest. | — | P0 |

### Example: `StudyCreate`

```json
{ "title": "Meal-kit pricing", "decision_question": "Which price point should we launch the weekly meal-kit at for working parents?",
  "context": "Dhaka-based startup; competitors …", "market": { "region": "US", "age_min": 25, "age_max": 45, "occupation_keywords": ["teacher","nurse","engineer"] },
  "scenarios": [ { "label": "A: 450", "description": "Weekly kit at 450 BDT" }, { "label": "B: 600", "description": "Premium kit at 600 BDT" } ] }
```

The persona pack is US-only in P0, so the UI shows a region mismatch warning (02 R5).

## 5. Run states & event schema

### Run states

`PLANNING`, `AWAITING_APPROVAL`, `QUEUED`, `RUNNING`, `VERIFYING`, `PUBLISHED`, `CANCELLED`, `BUDGET_EXCEEDED`, `FAILED_POLICY`, `FAILED_VALIDATION`, `FAILED_LLM_OUTPUT`, `FAILED_PROVIDER`, `FAILED_INSUFFICIENT_DATA`, `FAILED_INTERNAL`.

- Terminal states are `PUBLISHED`, `CANCELLED`, `BUDGET_EXCEEDED` and every `FAILED_*` state.
- The active states, which the one-active-run uniqueness rule applies to, are `PLANNING` through `VERIFYING`.

### Event envelope (`events.schema.json`, `schema_version: 1`)

```json
{ "id": "run_01JH…:42", "run_id": "run_01JH…", "seq": 42, "ts": "2026-12-11T10:00:01.234Z",
  "mode": "LIVE", "type": "panel.progress", "node": "panel_fanout",
  "payload": { "completed": 18, "total": 48, "invalid": 1 } }
```

| `type` | Payload (summary) |
|---|---|
| `run.status_changed` | `{from, to, reason?}` |
| `plan.ready` | `{plan_version, estimate:{calls, tokens}}` |
| `node.started` / `node.completed` / `node.failed` | `{node, step_key?, summary?, error_code?}`. The summary is a user-facing structured sentence; it never contains chain-of-thought. |
| `tool.called` / `tool.completed` | `{tool, args_summary, result_summary, duration_ms}`. Arguments are redacted. |
| `panel.progress` | `{completed, total, invalid}` |
| `evidence.claims_extracted` | `{count, source_ids[]}` |
| `stats.ready` / `robustness.ready` | `{question_ids[], verdict_counts?}` |
| `critic.summary` | `{supported, partial, unsupported, contradicted, gaps}` |
| `replan.started` | `{reason, added_queries}` |
| `budget.updated` | `{used_calls, max_calls, used_tokens, max_tokens}` |
| `model.degraded` | `{from_provider, to_provider, reason}` |
| `brief.published` | `{brief_id, claim_counts}` |
| `run.completed` / `run.failed` / `run.cancelled` | `{status, failure?}` |

### SSE rules

- The SSE `id` field equals the event `id`.
- The server sends a comment line `: hb` every 15 s.
- On reconnect, the server replays every event with `seq > Last-Event-ID.seq`.
- REPLAY runs emit identical payloads with `mode:"REPLAY"`, paced at their original relative timing, or faster when `?speed=` is set.

## 6. AI service interfaces (agent schemas, Samprity)

These are the typed handoffs between nodes, stored in `contracts/agent/*.schema.json`:

- **`ResearchPlan`**: `{hypotheses[{id, text}], panel_spec{size 8..60, facets, min_personas}, questions[{id, text, kind: LIKERT5|CHOICE|OPEN, options?, paraphrase}], evidence_queries[≤8], probes[≤3], sensitivity{enabled, variants[]}, estimate{calls, tokens}}`. The server validates it: size bounds, unique question IDs, and no duplicate options (L17-5).
- **`PanelResponse.answer`**: `{question_id, likert?:1..5, choice?:string∈options, text?:≤600 chars, rationale_short?:≤200}`.
- **`ClaimDraft`**: `{type, section, text, citations[{target_kind, target_id, quote?}]}`.
- **`Critique`**: `{claims[{claim_ref, support, reason}], contradictions[], gaps[{hypothesis_id, missing}]}`.
- **`BriefDraft`**: `{sections[{key: SUMMARY|EVIDENCE|PANEL|ROBUSTNESS|CONTRADICTIONS|ASSUMPTIONS|VALIDATION_PLAN|LIMITATIONS, claim_ids[]}], validation_plan[{claim_id, test_type, description}]}`.

The tool I/O schemas are defined in `tools/registry.py`, which Samprity owns. Their implementations come from:

| Tool | Implementation owner |
|---|---|
| `select_personas` | Pantha, ML-02 |
| `compute_stats` / `compute_robustness` | Pantha, ML-04 / ML-05 |
| `search_evidence` | Pantha, BE-06 |
| `resolve_citation` | Pantha, BE-07 |

The signatures are fixed in C-02 and C-01.

## 7. Compatibility rules

1. `/v1` changes must be additive only: new optional fields, new endpoints, and new enum values. Clients must render unknown enum values as a neutral "Other" state.
2. Event consumers must ignore unknown `type` values. Breaking changes require bumping `schema_version` and serving both versions for one milestone.
3. Changes to contract files require a PR that updates the generated TS types and MSW fixtures, approved by the reviewers listed in ADR-012. CI (INF-03) fails on drift.

## 8. Data provenance & licensing

| Data | License | Use | Obligations |
|---|---|---|---|
| Nemotron-Personas-USA rev `5b4cd35a` | CC-BY-4.0 (D M11) | Persona pack | Attribution and a modification notice on the About page and in exports (BR-14). Do not present cards as real people. |
| Other Nemotron regional sets (P2) | CC-BY-4.0 (R) | Regional packs | Same as above; verify each dataset card |
| User uploads / fetched URLs | User's responsibility; terms checked | Evidence | Stored per workspace, purged per retention. robots.txt respected for fetches. |
| Legacy NC/academic datasets (L9) | NC / academic | **Not used** | — |
| Golden eval sets | Team-authored | Evals | In repo under `evals/` |

### Persona pack reproducibility

The persona pack can be rebuilt reproducibly with `make persona-pack DATASET_REV=5b4cd35a SEED=42`. The output manifest hash is recorded in `persona_pack.manifest` and in every run's `panel_member.selection_meta`.

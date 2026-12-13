# Spec: Chunk 1 (`C-01`) — OpenAPI Contract

**Task**: `C-01` (Chunk 1 — API contract, P0, 8 h)  
**Owner**: Pantha · **Reviewers / Approvers**: Tayeb, Samprity  
**Sources**:
- `planning/team/PANTHA_IMPLEMENTATION_TRACKER.md` (§1 `C-01`)
- `planning/06_CONTRACTS_AND_DATA.md` (§2–§5)
- `planning/09_TASKS_AND_ROADMAP.md` (`C-01`, `BE-03`, `INF-03`)
- `contracts/README.md`, `contracts/events.schema.json`, `contracts/agent/*.schema.json`
- `GLOSSARY.md` & `docs/adr/0001-prefixed-resource-ids.md`

---

## 1. Purpose & Unblocking Strategy

Deliver the single canonical HTTP API specification at `contracts/openapi.yaml` (plus `contracts/.spectral.yaml` for contract linting) covering every endpoint in `planning/06_CONTRACTS_AND_DATA.md` §4, shared schemas, auth, error envelopes, cursor pagination, optimistic concurrency, idempotency headers, and normal + error examples.

### C-00 Dependency Handling
`C-00` (`docs/costs.md`, Sazid) has not landed in the repository. Because `C-00`'s pgvector dimension `D` only affects `BE-01` (database schema), `C-01` **proceeds immediately** without blocking on `C-00`:
- `BudgetOverride` uses documented defaults and upper bounds (`max_usd`, `max_calls`, `max_tokens`) with non-binding descriptive defaults (`$5` cap per study run).
- `GET /v1/about` models tier names (`planner`, `respondent`, `critic`, `synthesizer`, `embed`) as string fields so `C-00` model selections slot in at runtime without a contract change.

---

## 2. Deliverables

1. `contracts/openapi.yaml` — OpenAPI **3.1.0** document.
2. `contracts/.spectral.yaml` — Spectral OpenAPI ruleset (`extends: ["spectral:oas"]` plus repo-specific checks for operation IDs, tags, descriptions, examples, and error responses).

---

## 3. Core Conventions & Cross-Cutting Rules

### 3.1 OpenAPI Version & C-02 Reuse
- Target **OpenAPI `3.1.0`** (`jsonSchemaDialect: https://json-schema.org/draft/2020-12/schema`).
- Directly `$ref` existing `C-02` JSON Schemas (`draft/2020-12`) to prevent schema drift:
  - `./agent/research_plan.schema.json` → `ResearchPlan`
  - `./agent/brief_draft.schema.json` → `BriefDraft` (for `sections` and `validation_plan`)
  - `./agent/panel_response.schema.json` → `PanelResponse` (for `answers`)
  - `./agent/tools.schema.json#/$defs/facets` → `MarketFacets`
  - `./agent/tools.schema.json#/$defs/persona_card` → `PersonaCard`
  - `./agent/tools.schema.json#/$defs/panel_stat` → `PanelStat`
  - `./agent/tools.schema.json#/$defs/compute_stats_out` → stats payload in `PanelStats`
  - `./agent/tools.schema.json#/$defs/compute_robustness_out` → robustness verdicts in `PanelStats`
  - `./events.schema.json` → `RunEvent` (SSE stream payload)

### 3.2 Authentication & Authorization
- Security scheme: `BearerAuth` (`type: http`, `scheme: bearer`, `bearerFormat: JWT` — Firebase ID token).
- Applied globally to all `/v1/*` routes; explicitly overridden to `security: []` on `GET /healthz`, `GET /readyz`, and `GET /v1/about` (or `BearerAuth` optional on `/v1/about` — public read of service/attribution metadata).
- Missing/invalid/expired token → `401 UNAUTHENTICATED`.
- Cross-workspace resource access → `404 NOT_FOUND` (never `403`, preventing IDOR).
- Write operations targeting a `DEMO` (`read_only: true`) workspace → `403 READ_ONLY_WORKSPACE`.

### 3.3 Type-Prefixed Resource IDs (ADR-0001)
All entity IDs match `^[a-z]+_[0-9A-Za-z]+$` (sortable alphanumeric body):
- `usr_...` (`User`)
- `ws_...` (`Workspace`)
- `std_...` (`Study`)
- `scn_...` (`Scenario`)
- `src_...` (`Source`)
- `chk_...` (`SourceChunk`)
- `run_...` (`Run`)
- `brf_...` (`Brief`)
- `clm_...` (`Claim`)
- `cit_...` (`Citation`)
- `per_...` (`Persona` / `PanelMember.persona_id`)
- `rsp_...` (`PanelResponse` item)
- `st_...` (`PanelStat`)
- `int_...` (`Interview`)
- `trn_...` (`InterviewTurn`)

### 3.4 Serialization, Pagination & Headers
- **JSON fields**: `snake_case`; timestamps in RFC 3339 (`format: date-time`).
- **Cursor pagination**:
  - Query parameters: `limit` (`integer`, default `20`, minimum `1`, maximum `100`), `cursor` (`string`, opaque).
  - Response envelope: `{ items: T[], next_cursor: string | null }`, ordered `(created_at desc, id desc)`.
- **Optimistic concurrency (`ETag` / `If-Match`)**:
  - `Study` and `Run` GET/POST/PATCH responses return `ETag: "<version>"` matching the integer `version` field in the JSON body.
  - `PATCH /v1/studies/{id}`, `POST /v1/runs/{id}:approve`, and `POST /v1/runs/{id}:cancel` require `If-Match` header, accepting either a quoted ETag (`"1"`) or raw integer string (`1`).
  - Stale version → `409 VERSION_CONFLICT`.
- **Idempotency (`Idempotency-Key`)**:
  - Required UUID (`format: uuid`) header on `POST /v1/studies/{id}/runs`, `POST /v1/runs/{id}:approve`, `POST /v1/runs/{id}:cancel`, `POST /v1/runs/{id}:replay`.
  - Duplicate key within 24h TTL replays the stored response status and body.
- **Rate Limiting**:
  - `429 RATE_LIMITED` includes `Retry-After` integer seconds header and `retry_after_s` in the error body.

### 3.5 Standard Error Envelope
All non-2xx JSON errors return:
```json
{
  "error": {
    "code": "VALIDATION_FAILED",
    "message": "Human-readable summary",
    "details": [{ "field": "decision_question", "issue": "must be at least 15 characters" }],
    "request_id": "req_01JH...",
    "retry_after_s": null
  }
}
```
Defined `ErrorCode` enum (matching `06 §3`):
`UNAUTHENTICATED` (401), `READ_ONLY_WORKSPACE` (403), `NOT_FOUND` (404), `VERSION_CONFLICT` (409), `INVALID_STATE` (409), `ACTIVE_RUN_EXISTS` (409), `PAYLOAD_TOO_LARGE` (413), `VALIDATION_FAILED` (422), `POLICY_REFUSED` (422), `SOURCE_FETCH_BLOCKED` (422), `RATE_LIMITED` (429), `INTERNAL` (500), `UNAVAILABLE` (503).

---

## 4. Endpoint Inventory

### 4.1 Identity & Workspaces
| Method & Path | Summary | Request / Params | Responses |
|---|---|---|---|
| `GET /v1/me` | Current user & workspaces | Auth | `200 MeResponse`, `401` |

### 4.2 Studies & Scenarios
| Method & Path | Summary | Request / Params | Responses |
|---|---|---|---|
| `GET /v1/workspaces/{ws}/studies` | List studies in workspace | `ws` (`ws_...`), `limit`, `cursor` | `200 Page<StudySummary>`, `401`, `404` |
| `POST /v1/workspaces/{ws}/studies` | Create study + 1..3 scenarios | `ws` (`ws_...`), `StudyCreate` | `201 Study` (+ `ETag`), `401`, `403`, `404`, `422` |
| `GET /v1/studies/{id}` | Get study detail | `id` (`std_...`) | `200 Study` (+ `ETag`), `401`, `404` |
| `PATCH /v1/studies/{id}` | Update study (and scenarios if no runs exist) | `id`, `If-Match`, `StudyPatch` | `200 Study` (+ `ETag`), `401`, `403`, `404`, `409` (`VERSION_CONFLICT` \| `INVALID_STATE`), `422` |
| `DELETE /v1/studies/{id}` | Cascade-delete study | `id` (`std_...`) | `204`, `401`, `403`, `404`, `409` (`INVALID_STATE` if run active) |

**Study mutability rules**:
- `lang` (`"en" | "bn"`, default `"en"`) and `persona_pack` (`"usa" | "bn_in_proxy"`, default `"usa"`) are required on `Study` / `StudySummary` and optional with defaults on `StudyCreate`.
- Once **any run** exists on the study, `lang`, `persona_pack`, and `scenarios` are immutable (`PATCH` attempting to modify them returns `409 INVALID_STATE`).
- While **any run is active** (`PLANNING`..`VERIFYING`), any `PATCH` or `DELETE` on the study returns `409 INVALID_STATE`.

### 4.3 Sources & Chunks
| Method & Path | Summary | Request / Params | Responses |
|---|---|---|---|
| `POST /v1/studies/{id}/sources` | Add URL source or upload file (≤ 10 MB pdf/txt/md) | `id`, `application/json` (`{ kind: "URL", uri, title? }`) **or** `multipart/form-data` (`file`, `title?`) | `202 Source` (`status: PENDING`), `401`, `403`, `404`, `413`, `422` (`VALIDATION_FAILED` \| `SOURCE_FETCH_BLOCKED`) |
| `GET /v1/studies/{id}/sources` | List study sources | `id`, `limit`, `cursor` | `200 Page<Source>`, `401`, `404` |
| `DELETE /v1/sources/{id}` | Remove source | `id` (`src_...`) | `204`, `401`, `403`, `404`, `409` (`INVALID_STATE` if active run) |
| `GET /v1/sources/{id}/chunks/{chunk_id}` | Fetch source chunk text & offsets | `id` (`src_...`), `chunk_id` (`chk_...`) | `200 SourceChunk`, `401`, `404` |

### 4.4 Runs, Lifecycle Actions & SSE Stream
| Method & Path | Summary | Request / Params | Responses |
|---|---|---|---|
| `POST /v1/studies/{id}/runs` | Start a run (planning phase) | `id`, `Idempotency-Key`, `RunCreate` | `202 Run` (+ `ETag`), `401`, `403`, `404`, `409` (`ACTIVE_RUN_EXISTS`), `422` (`VALIDATION_FAILED` \| `POLICY_REFUSED`), `429` |
| `GET /v1/studies/{id}/runs` | List study runs | `id`, `limit`, `cursor` | `200 Page<RunSummary>`, `401`, `404` |
| `GET /v1/runs/{id}` | Run snapshot | `id` (`run_...`) | `200 Run` (+ `ETag`), `401`, `404` |
| `POST /v1/runs/{id}:approve` | Approve / edit research plan | `id`, `Idempotency-Key`, `If-Match`, `RunApproveRequest` | `202 Run` (+ `ETag`), `401`, `403`, `404`, `409` (`VERSION_CONFLICT` \| `INVALID_STATE`), `422` |
| `POST /v1/runs/{id}:cancel` | Request cancellation | `id`, `Idempotency-Key`, `If-Match` | `202 Run` (+ `ETag`), `401`, `403`, `404`, `409` (`VERSION_CONFLICT` \| `INVALID_STATE`) |
| `POST /v1/runs/{id}:replay` | Create `REPLAY` copy of a terminal run | `id`, `Idempotency-Key` | `201 Run` (+ `ETag`), `401`, `403`, `404`, `409` (`INVALID_STATE` if source run is active \| `ACTIVE_RUN_EXISTS`) |
| `GET /v1/runs/{id}/events` | Resumable SSE stream | `id`, `Last-Event-ID` header, `?after_seq=` (`int >= 0`), `?speed=` (`number > 0`, REPLAY only) | `200 text/event-stream` (`RunEvent`), `401`, `404` |

### 4.5 Briefs, Claims & Panel Results
| Method & Path | Summary | Request / Params | Responses |
|---|---|---|---|
| `GET /v1/runs/{id}/brief` | Published brief JSON | `id` (`run_...`) | `200 Brief`, `401`, `404` |
| `GET /v1/runs/{id}/brief.md` | Published brief Markdown export | `id` (`run_...`) | `200 text/markdown`, `401`, `404` |
| `GET /v1/runs/{id}/claims` | Paginated claims | `id`, `limit`, `cursor`, optional `section`, `type`, `support` filters | `200 Page<Claim>`, `401`, `404` |
| `GET /v1/claims/{id}` | Claim detail with resolved citations | `id` (`clm_...`) | `200 ClaimDetail`, `401`, `404` |
| `GET /v1/runs/{id}/panel` | Selected panel members | `id`, `limit`, `cursor` | `200 Page<PanelMember>`, `401`, `404` |
| `GET /v1/runs/{id}/panel/stats` | Aggregated stats & robustness verdicts | `id` (`run_...`) | `200 PanelStats`, `401`, `404` |
| `GET /v1/runs/{id}/panel/responses` | Filterable panel responses | `id`, `limit`, `cursor`, `?persona_id=`, `?scenario_id=`, `?variant=` | `200 Page<PanelResponseItem>`, `401`, `404` |

### 4.6 Interviews (P1 Stretch — `BE-08`)
| Method & Path | Summary | Request / Params | Responses |
|---|---|---|---|
| `POST /v1/runs/{id}/personas/{pid}/interviews` | Start simulated interview (published runs only) | `id` (`run_...`), `pid` (`per_...`), `{ probe: string (5..500) }` | `201 Interview`, `401`, `403`, `404`, `409` (`INVALID_STATE` if run not `PUBLISHED`), `422` |
| `POST /v1/interviews/{iid}/turns` | Ask a follow-up question | `iid` (`int_...`), `{ text: string (1..1000) }` | `200 InterviewTurn`, `401`, `403`, `404`, `409`, `422`, `429` |

### 4.7 Metadata & Health
| Method & Path | Summary | Auth | Responses |
|---|---|---|---|
| `GET /v1/about` | Service version, models, persona packs, attribution & disclaimer | Optional / public | `200 About` |
| `GET /healthz` | Process liveness and in-process worker state | None (`security: []`) | `200 HealthStatus`, `503 HealthStatus` |
| `GET /readyz` | Readiness (DB connectivity and jobs migration version) | None (`security: []`) | `200 ReadyStatus`, `503 ReadyStatus` |

---

## 5. Component Schema Specifications

Key shapes not already fully pinned in `C-02` or `06 §4`:

- **`MeResponse`**: `{ user: { id, email, display_name }, workspaces: Workspace[] }` where `Workspace = { id, name, kind: "PERSONAL" | "DEMO", read_only: boolean }`.
- **`StudyCreate`**: `{ title (1..120), decision_question (15..500), context? (<= 4000), lang?: "en" | "bn" (default "en"), persona_pack?: "usa" | "bn_in_proxy" (default "usa"), market: MarketFacets, scenarios: ScenarioInput[] (1..3 items: { label, description }) }`.
- **`StudyPatch`**: `{ title?, decision_question?, context?, lang?, persona_pack?, market?, scenarios? }` (all optional; partial update for scalar fields + `market`, full replacement for `scenarios` when unlocked).
- **`Study`**: `{ id, workspace_id, title, decision_question, context, lang, persona_pack, market, scenarios: Scenario[], version, has_runs, active_run_id: string | null, created_at, updated_at }`.
- **`StudySummary`**: `{ id, workspace_id, title, lang, persona_pack, scenario_count, latest_run_status: RunStatus | null, version, created_at, updated_at }`.
- **`Source`**: `{ id, study_id, workspace_id, kind: "URL" | "FILE" | "SEARCH", uri: string | null, title, content_hash: string | null, status: "PENDING" | "READY" | "FAILED", bytes: integer | null, error_message: string | null, fetched_at: string | null, created_at }`.
- **`SourceChunk`**: `{ id, source_id, workspace_id, ordinal, text, char_start, char_end, created_at }`.
- **`BudgetOverride`**: `{ max_usd?: number (>0, <=50), max_calls?: integer (>=1), max_tokens?: integer (>=1000) }`.
- **`RunCreate`**: `{ mode?: "LIVE" | "LOCAL" | "FAKE" (default "LIVE"), seed?: integer, budget?: BudgetOverride }`.
- **`RunApproveRequest`**: `{ plan: ResearchPlan, plan_version: integer (>=1) }`.
- **`Run`**: `{ id, study_id, workspace_id, mode: "LIVE" | "LOCAL" | "FAKE" | "REPLAY", status: RunStatus, seed: integer, plan: ResearchPlan | null, plan_version: integer, budget: BudgetOverride, usage: { calls, tokens_in, tokens_out, est_cost_usd }, node_states: Record<NodeName, "PENDING" | "RUNNING" | "COMPLETED" | "FAILED" | "SKIPPED">, degraded: boolean, failure: Failure | null, cancel_requested: boolean, replayed_from_run_id: string | null, last_seq: integer, version: integer, created_at, updated_at }`.
- **`Brief`**: `{ id, run_id, study_id, sections: BriefDraft.sections, validation_plan: BriefDraft.validation_plan, claim_counts: { EVIDENCE, SYNTHETIC, ASSUMPTION }, withheld_claims_count: integer, disclaimer: string, attribution: string, published_at }`.
- **`Claim`**: `{ id, run_id, type: "EVIDENCE" | "SYNTHETIC" | "ASSUMPTION", section, hypothesis_id?: string | null, text, support: "SUPPORTED" | "PARTIAL" | "UNSUPPORTED" | "CONTRADICTED", robustness: "STABLE" | "FRAGILE" | "INCONCLUSIVE" | null, node, created_at }`.
- **`ClaimDetail`**: `Claim` + `citations: ResolvedCitation[]`, where `ResolvedCitation = { id, target_kind: "CHUNK" | "PANEL_STAT" | "RESPONSE", target_id, quote?: string | null, resolved: boolean, source_id?: string | null, source_title?: string | null, char_start?: integer | null, char_end?: integer | null, chunk_text?: string | null, stat?: PanelStat | null }`.
- **`PanelMember`**: `{ run_id, persona_id, pack_id, rank, score, card: PersonaCard, selection_meta: object }`.
- **`PanelStats`**: `{ run_id, seed, n_valid, n_invalid, stats: PanelStat[], robustness_verdicts: compute_robustness_out.verdicts }`.
- **`PanelResponseItem`**: `{ id, run_id, persona_id, scenario_id, variant, valid, answers: PanelResponse.answers, created_at }`.
- **`Interview`**: `{ id, run_id, persona_id, probe, turns: InterviewTurn[], created_at }`.
- **`InterviewTurn`**: `{ id, interview_id, ordinal, role: "USER" | "PERSONA", label: "SYNTHETIC", text, drift_flag: boolean, created_at }`.
- **`About`**: `{ service, version, git_sha, models: { planner, respondent, critic, synthesizer, embed }, persona_packs: [{ id, version, dataset_revision, card_count, region_label, attribution }], disclaimer }`.
- **`HealthStatus` / `ReadyStatus`**: `{ status: "ok" }` and `{ status: "ready", checks: { database, persona_pack, migration_head, worker_heartbeat } }`.

---

## 6. Verification & Acceptance Criteria

1. **Spectral Lint**:
   - Run `npx @stoplight/spectral-cli lint contracts/openapi.yaml --ruleset contracts/.spectral.yaml` → **0 errors**.
2. **TypeScript & MSW Generation Check**:
   - Run `npx openapi-typescript contracts/openapi.yaml -o /tmp/openapi-types.ts` (and verify mock generation compatibility, e.g. `msw` / schema parsing with no unresolved `$ref`s or unsupported OpenAPI constructs).
3. **Existing C-02 Contract Suite**:
   - Run `python contracts/validate.py` → exit 0 (confirming no C-02 regressions).
4. **Approvals**:
   - Explicit sign-off from **Tayeb** (frontend / MSW / TS types) and **Samprity** (agents / C-02 alignment).

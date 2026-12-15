# Pantha’s implementation tracker

Use this checklist for the BebshaX V2 backend, data, evidence, and persona ML work assigned to Pantha. The [roadmap](../09_TASKS_AND_ROADMAP.md#1-task-table) defines assignments and acceptance criteria. The [team brief](PANTHA.md) and [handoff](../HANDOFF.md) define ownership and review expectations.

## Progress

The tracker starts with **15 planned tasks across nine chunks, estimated at 108 hours**, plus one unscheduled stretch task estimated at 4 hours. Completion is unverified at setup. Confirm the current state of each task against the branch, PRs, and checks before starting it.

| Order | Chunk | Task IDs | Estimate | Status |
|---|---|---|---:|---|
| 1 | API contract | C-01 | 8 h | Implemented locally. Review and merge to main pending. |
| 2 | Database foundation | BE-01 | 10 h | Baseline and vector revisions implemented on `codex/chunk-2-database-foundation`. Review, CI, and merge pending. |
| 3 | Auth and study APIs | BE-02 → BE-03 | 12 h | Merged to `main` on 13 Dec 2026. CI and staging smoke passed. Reviewer sign-off unverified. |
| 4 | Run lifecycle and live events | BE-04 → BE-05 | 14 h | Pending |
| 5 | Evidence retrieval | BE-06 | 12 h | Pending |
| 6 | Brief publishing | BE-07 | 6 h | Pending |
| 7 | Persona packs and selection | ML-01 → ML-06 → ML-02 → ML-03 | 30 h | Pending |
| 8 | Statistics and robustness | ML-04 → ML-05 | 12 h | Pending |
| 9 | Retrieval evaluation | ML-07 | 4 h | Pending |
| 10 | Interview API | BE-08 | 4 h | Unscheduled stretch |

**Current task** · BE-01 integration. The branch contains the application baseline and the Source Chunk vector revision.

**Pending** · Sazid’s review, CI, and merge for BE-01.

**Last completed** · Add the task ID, PR link, and date when a task lands.

### When to switch tasks

- Keep one task in implementation and at most one in review. Within a chunk, hand off one task ID at a time.
- Start with C-01 and then BE-01. Protect the critical path through BE-06. Once BE-01 is ready, the BE-06 extraction and full-text search work can start while Samprity finishes AI-02.
- If a backend dependency blocks the next task, pick up ML-01 once Sazid’s INF-04 is ready, or ML-04 once Samprity’s C-02 is ready. Review C-02 tool signatures early. ML-02 can start after ML-01 if ML-06 is waiting.
- The plan targets Dec 11 for contract approval, about Dec 16 for a FAKE run through the real API and SSE on staging, about Dec 18 for a LIVE Bangla run, about Dec 21 for selector, robustness, and retrieval evaluation, and Dec 22 for the feature freeze. Dates are Asia/Dhaka. See the [roadmap milestones](../09_TASKS_AND_ROADMAP.md) and [individual gates](PANTHA.md#outputs-and-acceptance).

## Agent handoff

Use this prompt with the next task ID and its section below.

> Implement `<task ID>` from `planning/team/PANTHA_IMPLEMENTATION_TRACKER.md`. Read its roadmap row and linked specifications. Inspect the current implementation, shared contracts, and fixtures. Confirm the listed dependencies and reuse existing work. Implement the unchecked steps for this task, add or update coverage for its acceptance criteria, and run the relevant checks. In your handoff, report the files changed, commands and results, remaining dependencies, and reviewer. Update the task checkboxes only with verified results and leave the completion box open until CI, review, and merge are confirmed.

Follow the [team handoff](../HANDOFF.md#working-rules-non-negotiable) for shared contract changes and task PR review. Preserve workspace isolation and the required labels for simulated, proxy, and replay output. Coordinate changes to event schemas, agents, and the model gateway with Samprity, job infrastructure with Sazid, and frontend code with Tayeb.

## 1. API contract

### C-01 · OpenAPI contract

**P0 · 8 h · Needs C-00 (Sazid) · Approvals from Tayeb and Samprity**  
Source: [Contracts and data](../06_CONTRACTS_AND_DATA.md) §3–4.

- [ ] Define shared request and response schemas, auth, errors, cursor pagination, and relevant headers in `contracts/openapi.yaml`.
- [ ] Cover all §4 endpoints, including studies, scenarios, sources, runs, events, and briefs. Add examples for normal and error responses.
- [ ] Pass Spectral lint, confirm frontend MSW mocks generate, and obtain both approvals.
- [ ] C-01 complete · PR and evidence: _add link_

## 2. Database foundation

### BE-01 · Models, migrations, and workspace scoping

**P0 · 10 h · Needs C-01 and INF-04 (Sazid) · Reviewer Sazid**  
Source: [Contracts and data](../06_CONTRACTS_AND_DATA.md) §2.

- [x] Add SQLAlchemy models and the `0001_baseline` Alembic migration for the application tables. Use type-prefixed string keys per ADR 0001 and initialize `run.event_seq` at zero for the future SSE writer.
- [x] Store Source Chunk offsets, text, and the GIN full-text index in `0001_baseline`. Enable pgvector and add the nullable `vector(768)` column and cosine HNSW index in `0002_source_chunk_embedding` for `gemini-embedding-2`.
- [x] Add the workspace-scoped repository helper and verify it cannot issue an unscoped query through its interface.
- [x] Check upgrade, downgrade and re-upgrade on disposable databases, both from empty and from a database with the queue migrations and a sample job already present. Keep `jobs` and `jobs_schema_migrations` outside Alembic and verify the sample job and queue migration records survive.
- [x] Verify the Alembic head directly. The current `/readyz` probe covers DB connectivity and the queue migration version. Coordinate any application migration check with Sazid before using it as a deployment gate.
- [ ] BE-01 complete · PR and evidence: _add link_

Local verification on disposable PostgreSQL 16.2 with pgvector 0.6.2 and
Python 3.12.16 passed 288 tests with
`python -m pytest -q -p no:cacheprovider services/core/tests/integration services/core/tests/unit`.
The run covered the existing queue suite, empty and queue-populated migration
round trips, and the vector upgrade from an existing baseline with Chunks.
Alembic reported no application schema drift at head. Seven warnings came
from existing LangGraph unit tests. Sazid’s review, CI, and merge are pending.


## 3. Auth and study APIs

BE-02 and BE-03 merged together in [PR #8](https://github.com/Tayebbb/BebshaX-V2/pull/8) on 13 Dec 2026 (Asia/Dhaka). The merge commit `bae29e6` passed [CI](https://github.com/Tayebbb/BebshaX-V2/actions/runs/49141843162), including PostgreSQL integration, migration, and contract checks, and [staging smoke](https://github.com/Tayebbb/BebshaX-V2/actions/runs/49141843167). The PR has no recorded review submissions. Source creation in shared environments remains gated on BE-06 ingestion as specified.

### BE-02 · Authentication and workspaces

**P0 · 6 h · Needs BE-01 · Reviewer Sazid**

- [x] Implement Firebase token verification and `GET /v1/me`. Provision personal and DEMO workspaces.
- [x] Verify expired or tampered tokens return `401`, foreign workspace resources return `404`, and DEMO mutations return `403 READ_ONLY_WORKSPACE`.
- [ ] BE-02 complete · Sazid’s review sign-off unverified.

### BE-03 · Studies, scenarios, and sources

**P0 · 6 h · Needs BE-02 · Reviewer Tayeb**  
Sources: [Contracts and data](../06_CONTRACTS_AND_DATA.md) §3–4 and [evaluation cases](../08_EVALUATION_AND_DEMO.md).

- [x] Implement workspace-scoped CRUD with BR-5 and BR-9 validation and the `lang` and `persona_pack` fields.
- [x] Implement `If-Match` for edits and cursor pagination for lists. Verify the API behavior in E1, E5 (API portion), E6, and E7.
- [ ] BE-03 complete · Tayeb’s review sign-off unverified.

## 4. Run lifecycle and live events

### BE-04 · Runs, state transitions, and jobs

**P0 · 8 h · Needs BE-01 and INF-05 (Sazid) · Reviewer Samprity**  
Source: [Contracts and data](../06_CONTRACTS_AND_DATA.md) §4–5.

- [ ] Implement the runs API and state machine, with the one-active-run constraint and stored responses for `Idempotency-Key`.
- [ ] Add approval, cancellation, and replay. Enqueue workflow jobs through INF-05 and check successful handoff to the worker.
- [ ] Verify illegal transitions return `409 INVALID_STATE` and duplicate idempotency keys return the stored response.
- [ ] BE-04 complete · PR and evidence: _add link_

### BE-05 · Resumable server-sent events

**P0 · 6 h · Needs BE-04 and C-02 (Samprity) · Reviewer Tayeb**

- [ ] Add a `run_event` writer that assigns sequence numbers and an SSE endpoint with heartbeats and resume support via `Last-Event-ID` or `after_seq`.
- [ ] Validate emitted events against C-02. Verify reconnect produces a gapless, duplicate-free sequence.
- [ ] BE-05 complete · PR and evidence: _add link_

## 5. Evidence retrieval

### BE-06 · Ingestion and hybrid search

**P0 · 12 h · Needs BE-01 and AI-02 (Samprity) for embeddings · Reviewer Sazid**  
Sources: [AI and ML architecture](../05_AI_ML_ARCHITECTURE.md), [engineering and deployment](../07_ENGINEERING_AND_DEPLOYMENT.md) §6, and [evaluation cases](../08_EVALUATION_AND_DEMO.md).

- [ ] Implement SSRF-safe source fetching, PDF and text extraction, and chunking with hashes and source offsets. Verify the fetcher passes the defensive E16 check.
- [ ] Implement the full-text baseline. When the gateway’s `embed` tier is ready, add embeddings and combine full-text and vector results with reciprocal rank fusion in `search_evidence`.
- [ ] Compare hybrid search against full-text search on 20 labeled queries. Record whether hybrid search passes the roadmap’s improvement gate.
- [ ] BE-06 complete · PR and evidence: _add link_

## 6. Brief publishing

### BE-07 · PublishGate, citations, and export

**P0 · 6 h · Needs BE-04 and C-02 · Reviewer Samprity**

- [ ] Implement `resolve_citation` and PublishGate with BR-2, BR-3, BR-4, and BR-6. Coordinate the synthesizer handoff with Samprity.
- [ ] Add brief and claims read endpoints and Markdown export with the disclaimer and CC-BY attribution required by BR-14.
- [ ] Verify E2–E4, E8, and E9, including the required export text.
- [ ] BE-07 complete · PR and evidence: _add link_

## 7. Persona packs and selection

### ML-01 · Reproducible base pack

**P0 · 8 h · Needs INF-04 (Sazid) · Reviewer Samprity**  
Source: [AI and ML architecture](../05_AI_ML_ARCHITECTURE.md) §4.

- [ ] Implement `make persona-pack` with a pinned dataset revision, normalization, deduplication, split seed 42, per-field provenance, and BR-8 validation.
- [ ] Generate and upload the pack and attributed manifest. Verify the manifest at startup, hash-identical rebuilds, and zero violating cards in E14.
- [ ] ML-01 complete · PR and evidence: _add link_

### ML-06 · Bengali-speaking India proxy pack

**P0 · 6 h · Needs ML-01 · Reviewer Samprity**

- [ ] Build `bn_in_proxy` from the documented pinned Nemotron-Personas-India revision and `en_IN` split. Filter for West Bengal or Bengali and apply the approximate 50,000-card cap.
- [ ] Put `Bengali-speaking India (proxy for Bangladesh)` in every card’s `region_label`. Verify hash-identical rebuilds and CC-BY attribution in the manifest.
- [ ] Add 10 Bangla or Banglish briefs to the selector relevance set.
- [ ] ML-06 complete · PR and evidence: _add link_

### ML-02 · Deterministic persona selector

**P0 · 8 h · Needs ML-01 · Reviewer Samprity**

- [ ] Implement `select_personas` with facet filtering, BM25 and TF-IDF rank fusion, maximal marginal relevance, and seeded sampling.
- [ ] Verify repeatability for a fixed seed and abstention without padding on the no-match fixture.
- [ ] ML-02 complete · PR and evidence: _add link_

### ML-03 · Selector relevance evaluation

**P0 · 8 h · Needs ML-02 and ML-06 · Reviewer and second labeler Samprity**  
Source: [Evaluation plan](../08_EVALUATION_AND_DEMO.md) §2.

- [ ] Assemble and label the 120-item relevance set with Samprity, including the briefs contributed by ML-06.
- [ ] Report κ and nDCG@10 with confidence intervals. Record whether the results confirm or change ADR-008.
- [ ] ML-03 complete · PR and evidence: _add link_

## 8. Statistics and robustness

### ML-04 · Deterministic statistics

**P0 · 8 h · Needs C-02 (Samprity) · Reviewer Samprity**  
Source: [AI and ML architecture](../05_AI_ML_ARCHITECTURE.md) S3.

- [ ] Implement `compute_stats` for distributions, seeded bootstrap confidence intervals, paired scenario differences, and FR-18 diversity metrics.
- [ ] Add property tests and verify byte-identical output for identical inputs and seed under NFR-4.
- [ ] ML-04 complete · PR and evidence: _add link_

### ML-05 · Robustness verdicts

**P1 · 4 h · Needs ML-04 · Reviewer Samprity**  
Sources: [AI and ML architecture](../05_AI_ML_ARCHITECTURE.md) S4 and [evaluation plan](../08_EVALUATION_AND_DEMO.md) §3.

- [ ] Implement `compute_robustness` and verify `STABLE`, `FRAGILE`, and `INCONCLUSIVE` against the documented planted cases.
- [ ] ML-05 complete · PR and evidence: _add link_

## 9. Retrieval evaluation

### ML-07 · Full-text, hybrid, and contextual retrieval comparison

**P1 · 4 h · Needs BE-06 · Reviewer Samprity**  
Source: [Evaluation plan](../08_EVALUATION_AND_DEMO.md) §3 and ADR-005.

- [ ] Build 40 labeled query-to-chunk pairs, including Bangla queries.
- [ ] Compare recall@8 for full-text search, hybrid search, and hybrid search with contextual chunk headers. Report the paired bootstrap confidence interval and apply the roadmap gate for enabling headers.
- [ ] ML-07 complete · PR and evidence: _add link_

## 10. Interview API stretch

### BE-08 · Published-run interviews

**P1 · 4 h · Needs BE-04 and C-01 · Reviewer Tayeb · Unscheduled**  
Source: [Contracts and data](../06_CONTRACTS_AND_DATA.md) §4.

- [ ] Confirm the team schedules this stretch task after M3 closes and before the Dec 22 freeze.
- [ ] Implement the interview API with workspace scoping, published-run eligibility, and turn rate limits. Verify unpublished runs return `409` and limits are enforced.
- [ ] BE-08 complete · PR and evidence: _add link_

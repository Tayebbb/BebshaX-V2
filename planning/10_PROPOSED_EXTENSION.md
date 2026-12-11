# 10 — Architecture Addendum: Customer Genome & Research Intelligence

**BebshaX V2 | Proposed extension | 11 December 2026 (BD)**

**Status:** Awaiting team approval. This document contains only incremental architecture and tasks. It supplements, does not replace, 00–09 and HANDOFF. All existing policy, contracts, ownership, deadlines and release gates remain in force. No feature below is claimed implemented.

## 1. Objective

Strengthen Customer Genome alignment and competition technology coverage with a customer/evidence knowledge graph, graph-assisted retrieval, and a reproducible research lakehouse. Additional integrations must support a real user journey, demonstrate actual execution and have measurable acceptance tests.

The product remains **pre-research triage**. Neither graph relationships nor historical synthetic responses constitute observed customer behaviour, market share or demand forecasts.

## 2. Incremental architecture

```mermaid
flowchart TD
    PG[(Postgres authoritative records)] --> O[Transactional projection outbox]
    O --> W[Worker projection jobs]
    W --> N[(Neo4j knowledge graph)]
    W --> L[(Delta Lake on object storage)]
    N --> G[Bounded graph retrieval]
    PG --> H[Existing hybrid retrieval]
    G --> H
    H --> A[Evidence Analyst]
    A --> V[Existing verification and PublishGate]
    V --> PG
    L --> D[DuckDB analytical reader]
    N --> API[Scoped read API]
    D --> API
    API --> UI[Genome Explorer and Research History]
    API --> M[Read-only MCP interfaces]
    Z[n8n opt-in watchlist] --> API
```

### Storage responsibilities

| Component | New responsibility | Not responsible for |
|---|---|---|
| Neo4j | Scoped relationship projection, claim provenance and graph-assisted retrieval | Auth, canonical citations, publication |
| Delta Lake (delta-rs, Parquet, PyArrow) | Versioned research snapshots and analytical data | Transactions for live runs |
| DuckDB | Read-only analytical SQL on authorized Delta snapshots | Serving arbitrary user SQL |
| GCS (local filesystem for development) | Private lakehouse objects | Public access or shared cross-tenant datasets |
| Existing Postgres | Canonical IDs, claims, authorization, outbox and projection status | Duplicated business authority in auxiliary stores |

Use the existing worker and job queue; no Spark, Kafka or additional orchestration cluster. Neo4j and lakehouse must be independently feature-flagged. Use a compatible pinned Delta reader and prove cloud storage access in a spike before committing to deployment.

## 3. Customer Genome Explorer — Neo4j + Graph RAG

### 3.1 Product capability

A founder can explore how a proposed customer segment, its simulated objections/preferences, the compared scenarios, external evidence, and real-world validation tasks connect. Clicking a claim reveals its type, support status, relevant source span, or simulated response lineage. A graph is an exploration interface, not a customer identity graph.

### 3.2 Graph model

| Node | Key information |
|---|---|
| Study, Run, Scenario | Canonical IDs, workspace, run mode |
| Segment, Persona | Segment definition, synthetic flag, region/proxy, pack revision |
| Response | Canonical response ID, variant, scenario, validity, synthetic flag |
| Hypothesis, Theme | Candidate motivation/objection, extraction provenance, unvalidated status |
| Claim | Claim ID, type, verification status, publication status |
| Source, Chunk | Source ID, chunk ID, content hash, exact span reference |
| ValidationTest | Test ID, method, question or experimental design |

Edges: `HAS_RUN`, `COMPARES`, `BELONGS_TO`, `PROVIDED`, `UNDER_SCENARIO`, `EXPRESSES_HYPOTHESIS`, `DERIVED_FROM`, `SUPPORTED_BY`, `CONTRADICTS`, `REQUIRES_VALIDATION`.

- Every projected node/edge is workspace-scoped and tied to canonical records; use composite uniqueness constraints and parameterized queries.
- SUPPORT edges originate only from verified supporting citations. A synthetic response is never an evidence source; association is not proof.
- Prefer deterministic themes from typed questions/response fields. Optional extracted themes are unverified hypotheses and must retain response IDs.
- Show only authorized published findings in the explorer; unpublished drafts are not surfaced.
- Projection is idempotent using event IDs/canonical versions. Retry without duplication; reconcile updates/deletes and remove orphaned links. Expose stale/error status.

### 3.3 Graph-assisted retrieval

1. Index scoped source/chunk relationships upon ingestion, BEFORE the Evidence Analyst needs them; do not depend on final briefs.
2. Start from current-study authorized entities, source/chunk IDs and hybrid hits.
3. Traverse bounded neighborhoods (maximum 2 hops, candidate cap 30) to locate related external chunks.
4. Fuse graph, lexical and vector candidates via deterministic RRF; deduplicate by canonical chunk ID. Only canonical authorized chunks go to the LLM.
5. Preserve the existing tool-call/budget limits and citation verification. Graph unavailability falls back to baseline hybrid retrieval and is recorded.
6. Evaluate hybrid vs hybrid+graph on the existing labelled retrieval set (including Bangla): recall@8, MRR, latency and citation validity; additionally plant cross-workspace and synthetic-as-evidence attacks. Retain graph retrieval as default only if it establishes meaningful measured value without security or quality regression.

A graph visualization alone is not Graph RAG. Demonstrate a trace where traversal actually supplies an eligible chunk to retrieval.

## 4. Research Intelligence Lakehouse

### 4.1 Medallion tables

| Layer | Incremental datasets |
|---|---|
| Bronze | Immutable append-only run events, response attempts, source metadata/extract references, model accounting records; sanitized allowlisted payloads only |
| Silver | Schema-valid responses, normalized source/chunk references, claim verification results, model-call summaries; invalid responses separately counted |
| Gold | Per-run scenario statistics, robustness verdicts, evidence coverage, latency/cost rollups and evaluation summaries |

All tables retain workspace_id, study_id, run_id, event/record ID, schema version, run mode, degraded flag, synthetic/proxy metadata where relevant, ingestion time and provenance. Gold statistics are projected from canonical computed statistics, not recomputed differently in SQL.

### 4.2 Pipeline

- Commit canonical records and projection event atomically in Postgres; async worker processes events with dedupe keys and bounded retries.
- Maintain one writer per table or serialize commits; advance checkpoints only after durable commit. Avoid dual-write publication failures.
- Use tenant-isolated paths, private buckets, least-privilege service credentials and explicit deletion/retention jobs. Do not export credentials, raw personal identifiers, full model prompts or private documents unnecessarily.
- Save a run manifest with table versions, schema revision, seed, input hash, persona-pack revision, mode and model/prompt identifiers. Versioning supports reproducible historical reads, not guaranteed repeatable model outputs.
- Provide bounded parameterized analytical endpoints. Never accept raw SQL or object paths from users.
- Projection failure must not block the authoritative run; show history as delayed/unavailable. Rebuild from authorized canonical records.
- Exclude FAKE/REPLAY/degraded runs from normal live evaluation aggregates; show them only in explicitly filtered views. A replay does not constitute a new independent experiment.

### 4.3 Product capability

**Research History:** compare two versions of a study; inspect sample sizes, seed, scenario intervals, stability, evidence-support counts and cost. Provide a snapshot identifier and explain why differences may occur (changed inputs, model or sources). Never aggregate synthetic preferences into market estimates. Keep comparison within the same authorized workspace; flag incompatible scenarios instead of silently comparing them.

**Acceptance:** two runs produce distinct versioned manifests; reading the first snapshot after the second yields its original results; retry does not double-count; cross-workspace access fails; source deletion policy is tested.

## 5. Additional score-oriented extensions

| Extension | Meaningful implementation | Scope guard |
|---|---|---|
| MCP expansion | Keep original evidence/brief server; add scoped Genome and Analytics read interfaces. Demonstrate actual MCP discovery and calls from a client (including optional fourth verification interface only if genuinely distinct). | No arbitrary Cypher/SQL or write tools; do not count duplicate aliases as separate servers. |
| Cross-model evaluation | Add controlled evaluation adapters for additional approved model families where affordable; compare identical scenario/question conditions with fresh context and measured verdicts. | No production provider proliferation; maintain budget/accounting; controlled comparisons separate from degraded failover. |
| Advanced ingestion | Add Trafilatura for permitted HTML, PyMuPDF for exact PDF spans, Docling structured parsing for table/section-heavy documents, optional sandboxed Playwright only when static extraction fails. | Existing SSRF, timeout, redirect, size and licensing rules; browser blocks private-network/subresource requests; preserve original offsets and provenance. |
| Workflow automation | n8n opt-in Research Watchlist: scheduled access to approved sources, detect changed content hash, create review notification. | Authenticated narrow service endpoint; no automatic paid simulation or unapproved source access; rate limit and stop/unsubscribe controls. |
| Simulation quality | Deterministic duplicate/near-duplicate, invalid-rate, attribute conflict and homogeneity warnings; optional evaluated anomaly model only if sufficient data. | Never infer real population validity; no padding, automatic suppression or fabricated quality scores. |
| Visual tooling | D3 graph explorer; existing Recharts for history/intervals; optional ECharts only for distinct heatmaps; optional Grafana for actual telemetry. | Prefer accessible table fallback and reuse existing charting. |
| Frontend AI tools | Record meaningful contributions from approved tools in a design/dev provenance log (prototype, component, shipped implementation). | Do not add tools for checkbox count; mock screens explicitly marked. |

No demand forecasting, real-customer identity resolution, or speculative deep-learning training is added. Additional model families, extraction methods and tooling count only if actually used and eligible under organizer rules.

## 6. Incremental contract changes

Pantha owns OpenAPI; Samprity owns event/agent schemas. Names below are proposals to reconcile with 06, not standalone competing contracts.

- Read endpoints: `GET /v1/runs/{run_id}/genome` (bounded graph, cursor/filter), `GET /v1/runs/{run_id}/snapshot`, `GET /v1/studies/{study_id}/history`, `GET /v1/studies/{study_id}/compare?left=...&right=...`.
- DTOs: GenomeNode, GenomeEdge, ProjectionStatus, ResearchSnapshot, ResearchComparison. All references resolve through scoped repositories; foreign IDs return existing not-found envelope.
- New optional events: `projection.status` (target, state, source_version, error_code); `watchlist.source_changed` only if watchlist ships. Projection status is separate from run success.
- MCP tools: `get_genome_neighbors`, `get_segment_hypotheses`, `get_research_snapshot`, `compare_studies`; existing evidence/brief tools unchanged. Typed limits; no raw graph query.
- Mock fixtures include ready/pending/failed/empty, mixed claim types, proxy labels and inaccessible cross-workspace IDs.

## 7. Extra tasks by current role

Estimates are incremental person-hours for thin MVPs; review and tests included. P1-A = recommended extension after corresponding core dependencies pass; P2-A = cuttable score optimization. No new work displaces original P0 tasks. Each task has one owner and one reviewer.

### Pantha — backend, data, retrieval and statistics

| ID | Priority | Task / deliverable | Depends on | h | Reviewer | Acceptance |
|---|---|---|---|---:|---|---|
| AX-BE-01 | P1-A | Incremental OpenAPI/DTOs, outbox schema, projection status and scoped data interfaces | C-01, BE-01 | 3 | Tayeb | Contract lint, generated mocks, migration and tenant tests pass |
| AX-BE-02 | P1-A | Neo4j repository, constraints, idempotent projections for sources and published run graph | AX-BE-01, BE-06, BE-07, AX-INF-01 | 6 | Samprity | Graph populated from actual run; replay/update/delete and isolation tested |
| AX-BE-03 | P1-A | Graph candidate retrieval, RRF integration, baseline ablation | AX-BE-02, ML-07 | 4 | Samprity | Retrieval trace, recall/MRR report, bounded traversal and fallback tests |
| AX-BE-04 | P1-A | Delta Bronze/Silver/Gold writers, snapshot manifest, DuckDB read endpoints | AX-BE-01, ML-04, AX-INF-01 | 7 | Sazid | Two versioned snapshots, dedupe, exact stats parity, scoped read tests |
| AX-BE-05 | P2-A | Additional HTML/PDF/table extraction methods and optional safe browser extraction | BE-06 | 4 | Sazid | Method-specific fixtures, span/provenance and SSRF regressions pass |
| AX-BE-06 | P2-A | Deterministic simulation quality flags | ML-04, ML-05 | 2 | Samprity | Planted duplicates/conflicts flagged, normal fixtures unchanged |
| AX-BE-07 | P2-A | Narrow watchlist source-check endpoint and scoped subscription records | BE-03, BE-06 | 2 | Sazid | Opt-in/out, auth, rate-limit and changed-hash tests |

**Incremental total: 28 h.** Pantha retains canonical data and retrieval ownership; no AI orchestration changes in this workstream.

### Samprity — agents, gateway, MCP and AI evaluation

| ID | Priority | Task / deliverable | Depends on | h | Reviewer | Acceptance |
|---|---|---|---|---:|---|---|
| AX-AI-01 | P1-A | Extend event/tool schemas and fixtures for optional projection states and graph/analytics reads | C-02, AX-BE-01 | 2 | Pantha | Schema-valid fixtures and contract CI; no breaking changes |
| AX-AI-02 | P1-A | Wire graph-assisted search into existing Evidence Analyst, preserve call limits, untrusted-content handling and canonical verification | AI-05, AX-BE-03 | 3 | Pantha | Graph retrieval shown in trace, injected graph text cannot alter instructions, verifier unchanged |
| AX-AI-03 | P1-A | Extend MCP with genuine Genome and Analytics interfaces; test client discovery and consumption | AI-13, AX-BE-02/04 | 5 | Pantha | Inspector/client transcript for actual tool use; foreign IDs rejected; read-only |
| AX-AI-04 | P2-A | Cross-provider controlled robustness/eval adapters and report | AI-02, AI-09, EV-02 | 4 | Sazid | Fresh calls, budgets, per-provider call logs and measured comparison; degraded runs excluded |
| AX-AI-05 | P2-A | Optional distinct verification MCP interface if useful and eligible; not an alias of existing tools | AX-AI-03 | 2 | Pantha | Independent client workflow and scoped claim-support output |
| AX-AI-06 | P1-A | Update method page content and submission video evidence for implemented additions | AX-AI-02/03, SUB-02 | 2 | Sazid | Accurate labels and traceable recorded demonstrations; planned features clearly labelled |

**Incremental total: 18 h.**

### Tayeb — frontend, Bangla UX and business validation

| ID | Priority | Task / deliverable | Depends on | h | Reviewer | Acceptance |
|---|---|---|---|---:|---|---|
| AX-FE-01 | P1-A | Customer Genome Explorer: D3 graph, node inspection, source/claim links and accessible list fallback | FE-06, AX-BE-01 | 6 | Pantha | Mock + live graph; synthetic/proxy provenance everywhere; keyboard and mobile path |
| AX-FE-02 | P1-A | Research History and snapshot comparison: Recharts, version and mode filters, delayed/error states | FE-06, AX-BE-01 | 4 | Pantha | Two real snapshots compare; intervals/N/seed shown; incompatible comparisons blocked |
| AX-FE-03 | P2-A | Evidence ingestion metadata and simulation-quality warnings | AX-BE-05/06 | 2 | Samprity | Source method/limitations visible; warnings do not imply population validity |
| AX-FE-04 | P2-A | Watchlist opt-in/out and change review UI | AX-BE-07, AX-INF-03 | 2 | Sazid | User controls subscription; no automatic paid run |
| AX-FE-05 | P2-A | AI-assisted frontend provenance log and targeted bonus-tool contribution; founder feedback on graph/history | BIZ-01, AX-FE-01/02 | 2 | Sazid | Actual contribution linked to commits/artifacts; feedback labelled observed or pending |

**Incremental total: 16 h.**

### Sazid — infrastructure, integration, security and submission

| ID | Priority | Task / deliverable | Depends on | h | Reviewer | Acceptance |
|---|---|---|---|---:|---|---|
| AX-INF-00 | P1-A | Confirm category, scoring caps, MCP counting/reuse, eligible tools, proof and post-deadline edits with organizers | C-00 | 1 | Samprity | Dated source/contact and score eligibility recorded |
| AX-INF-01 | P1-A | Neo4j and Delta/GCS deployment spike, pinned images/dependencies, secrets, optional compose profile and flags | INF-04, INF-06 | 4 | Pantha | Clean local + staging smoke; versioned Delta read; private connections; rollback |
| AX-INF-02 | P1-A | Projection job integration, telemetry, pending/error alerts, failure injection and recovery | INF-05, AX-BE-01/02/04 | 4 | Pantha | Crash/retry idempotency; original live run stays functional when auxiliary stores fail |
| AX-INF-03 | P2-A | n8n scheduled watchlist workflow and credential isolation | AX-BE-07 | 3 | Pantha | Actual changed-source workflow, retry/rate limits and opt-out tested |
| AX-INF-04 | P1-A | Cross-system E2E/security: graph/lake/MCP IDOR, deletes, synthetic labels, replay and offline fallback | AX-FE-01/02, AX-AI-03 | 4 | Tayeb | Reports tied to SHA; no cross-tenant leaks; fallback rehearsed |
| AX-INF-05 | P1-A | Score evidence ledger, dossier update and demo proof for accepted features | AX-INF-00, AX-INF-04 | 2 | Samprity | Every claimed capability has code path, test, trace/demo evidence and status |
| AX-INF-06 | P2-A | Optional Grafana dashboard for actual projection/LLM telemetry | INF-07, AX-INF-02 | 1 | Samprity | Real instrumented metrics, no mock throughput claims |

**Incremental total: 19 h.**

## 8. Effort, sequencing and cut order

| Owner | P1-A | P2-A | Added total |
|---|---:|---:|---:|
| Pantha | 20 | 8 | 28 |
| Samprity | 12 | 6 | 18 |
| Tayeb | 10 | 6 | 16 |
| Sazid | 15 | 4 | 19 |
| **Total** | **57** | **24** | **81** |

This is a proposed extra 81 h on top of the original ~410 h (~491 h overall). Confirm individual availability before accepting; Pantha is already on the critical path. Estimates assume modest datasets and thin integrations, not production hardening.

- **11–14 Dec:** organizer eligibility, architecture decision and contract/spike only where core work permits. Submission by 14 Dec 23:59 BD distinguishes implemented from planned; do not delay it.
- **15–18 Dec:** protect original end-to-end staging milestone. Parallel graph/storage spikes and UI fixtures only when prerequisites are ready.
- **19–21 Dec:** integrate Neo4j, graph retrieval, Delta snapshots, explorer/history and MCP; run comparative tests and score evidence review.
- **22 Dec:** feature freeze. Disable incomplete extensions via flags. 23–25 Dec remain rehearsal days.

If capacity slips, cut in this order: extra frontend tools/Grafana → fourth MCP interface → additional model adapters → n8n/watchlist → browser extraction and extra quality flags → optional ingestion enhancements → lakehouse history UI depth → extra analytics MCP → lakehouse beyond a single versioned snapshot → graph traversal beyond a minimal bounded query → graph explorer depth. If graph/lake spike fails or destabilizes core, disable the relevant extension and claim no points for it. Original roadmap cut order and all non-negotiable safeguards take precedence.

## 9. Scoring evidence and release acceptance

The technology-form opportunities previously discussed are **conditional**, not a guaranteed judging score: GraphDB (+5), Lakehouse (+3), retrieval (+3 to visible cap), MCP (up to +12), model tools (+3), frontend tools (+3), workflow automation (up to +4), extraction (+3), parsing (+1), storage targets (+1). These are provisional individual opportunities from the earlier screenshot interpretation; caps, current selections, overlap and eligibility must be reconciled by AX-INF-00. Do not sum as official points.

| Claim | Demonstrable evidence required |
|---|---|
| GraphDB | Neo4j query result from actual published run and matching UI graph |
| Graph RAG | Actual traversal-to-chunk trace, baseline comparison and resolving citations |
| Lakehouse | Delta table log/versions, two snapshot reads and DuckDB results |
| MCP | Server registry, distinct capabilities, actual authorized client calls |
| Models | Recorded model_calls or eligible development-tool contribution; exact model IDs |
| Ingestion | Real permitted inputs, extracted spans, method-specific tests |
| n8n | Actual workflow execution and source-change result |
| Visualization / analytics | Live data-backed interface and measured evaluation/quality results |

Maintain an evidence ledger with rubric field, eligibility source, owner, implemented/planned/disabled status, commit SHA, test/report path and demo timestamp. No simulated performance presented as real. Do not claim confirmed customer targeting effectiveness, demand, revenue or business-model validation without real evidence.

## 11. Recommended subset for the hackathon (proposal, 12 Dec)

Only low-risk items that strengthen the core claim ("honest, verified, robust synthetic research") and fit before the 22 Dec freeze are scheduled in 09 §1 and the team files. Total 9 h.

| ID | h | Why |
|---|---:|---|
| AX-INF-00 | 1 | Cheap; prevents claiming ineligible score items |
| AX-BE-06 + AX-FE-03 | 2 + 2 | Visible, deterministic, reinforces BR-1/BR-4 honesty |
| AX-AI-04 | 4 | Measured cross-model evidence strengthens robustness; cut first if M2 slips |

Deferred (not scheduled): Neo4j explorer, Graph RAG, Delta/DuckDB lakehouse, extra MCP interfaces, extra ingestion, n8n watchlist, Grafana. Reason: 70+ h of new infrastructure on a critical path (Pantha) with core work still unbuilt; revisit only after M3. Status of the full document remains "Awaiting team approval".

### Incremental release checklist

- [ ] Team approves architecture decisions and capacity.
- [ ] Existing P0 end-to-end, verification, budget, safety and localization gates remain green.
- [ ] Auxiliary store failures cannot bypass PublishGate or prevent core operation.
- [ ] Graph/lakehouse tenant isolation and retention/deletion tests pass.
- [ ] Every new view preserves simulation, proxy, replay and degraded labels.
- [ ] Actual capability evidence recorded; score claims reviewed by Sazid and Samprity.
- [ ] Feature flags, rollback and venue fallback rehearsed; no changes after freeze except approved fixes.


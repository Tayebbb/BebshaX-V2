# Chunk 5 · Evidence retrieval

**BE-06 · P0 · 12 h estimated · Owner Pantha · Reviewer Sazid**

**Status:** ready-for-human

Development is delivered. Staging verification, LIVE embedding verification and activation, and the official recall score remain open.

## Problem Statement

A Study owner can submit a Source through the existing API, but the accepted Source still needs a worker to extract and index its evidence. The current Run worker uses fixture search. The Evidence Analyst needs a real search tool that returns citable Source Chunks from the Sources pinned to its Run. Study owners also need failed ingestion to reach a clear outcome and expired Source data to be removed.

## Solution

Process accepted URL and upload Sources asynchronously. Make a Source ready when its Source Chunks become searchable in PostgreSQL. Ship ingestion and full-text search as the first deployable slice after the worker activation gate. Add hybrid search after the embedding path is verified. BE-06 is complete when hybrid search exceeds full-text search on the agreed evaluation and the ingestion, retention, and tool acceptance checks pass.

[Implementation tracker](../../planning/team/PANTHA_IMPLEMENTATION_TRACKER.md#5-evidence-retrieval) · [Roadmap](../../planning/09_TASKS_AND_ROADMAP.md#1-task-table) · [BE-03 handoff](../../docs/source-ingestion-handoff.md)

## User Stories

1. As a Study owner, I want to attach an ordinary web page or a direct PDF or text URL, so that I can use external material as evidence.
2. As a Study owner, I want PDF, plain-text, and Markdown uploads to become searchable, so that I can use material I already have.
3. As a Study owner, I want to see `PENDING`, `READY`, or `FAILED` on the existing Source API, so that I can tell whether ingestion is in progress, usable, or finished with an error.
4. As a Study owner, I want a safe error for a blocked, duplicate, unreadable, or unsupported Source, so that I can decide whether to attach a replacement.
5. As a Study owner, I want transient failures to retry and exhausted jobs to reach a terminal outcome, so that a Source does not stay pending indefinitely.
6. As a Study owner, I want deleted Sources to stay deleted even if a worker finishes late, so that I retain control of my evidence.
7. As a Study owner, I want full-text search to stay available while embeddings are delayed or unavailable, so that usable evidence remains searchable.
8. As a Study owner, I want Sources to expire 30 days after attachment, so that evidence retention has a predictable deadline.
9. As a Brief reader, I want to keep reading the published Brief after a Source expires, so that I can review the findings and identify Citations that can no longer be resolved.
10. As an Evidence Analyst, I want search to honor the Run's pinned Source IDs and Workspace boundary, so that I use only the Study evidence eligible for that Run.
11. As an Evidence Analyst, I want matching Source Chunks with their exact offsets, so that I can cite the evidence I retrieved.
12. As a reviewer, I want comparable English and Bangla retrieval results, so that I can verify whether hybrid search improves recall before BE-06 closes.

## Implementation Decisions

### Intake, dispatch, and recovery

- Preserve the authenticated Source API and its existing URL and upload request shapes, limits, authorization, and read endpoints. Accept submissions as `PENDING` with `202` when ingestion is enabled. Before acknowledging intake, commit the Source, the ingestion request, and staged upload bytes where applicable.
- Dispatch `source.ingest` through the shared queue with the stable `source-ingest:<source_id>` key. Retry pending dispatches and mark them `DISPATCHED` after enqueue succeeds. Recovery after enqueue and before the status write must reuse the same logical job. Reuse the existing queue retry, lease-fencing, and terminal reconciliation patterns.
- Resolve the Source using the job's trusted Workspace and Study scope before processing and again at commit. A late worker must leave a deleted or expired Source absent. Fence final writes against a stale lease or an already-terminal Source. Write all chunks, Source metadata, `READY`, and staging cleanup in one transaction. A repeated job must leave one set of Source Chunks and one terminal state.
- Retry temporary failures under the existing queue policy. Preserve staged bytes during retries. Reconcile a job that exhausts its attempts to `FAILED` even when its last worker never reached the handler's failure path. Permanent fetch-policy, duplicate-content, and extraction failures reach `FAILED` with a safe error. Terminal failure removes staged bytes and leaves no partially searchable chunks.
- Keep shared-environment intake and dispatch disabled until Sazid verifies that all active workers either handle `source.ingest` or filter it out and that a worker is available to process it. Preserve the existing `503 UNAVAILABLE` response while intake is disabled.

### Fetching, extraction, and provenance

- For URL Sources, apply the existing fetch policy for HTTP and HTTPS, destination and redirect validation, robots directives, time and response size limits, and allowed content types. Use the engineering plan's limit of three redirects, 10-second timeout, and 5 MB response cap. Keep document content inert throughout extraction. Record `SOURCE_FETCH_BLOCKED` for policy blocks using safe metadata.
- Extract readable text from HTML pages, text-bearing PDFs, plain text, and Markdown. Sources with unsupported content or no readable text reach `FAILED`. Enforce the existing upload limit separately from the URL response cap.
- Hash original fetched or uploaded bytes with SHA-256 and retain the origin on the Source. Match the BE-03 same-Study duplicate-content rule, including when a fetched response matches an existing upload. The duplicate URL Source fails and the existing Source remains usable.
- Build deterministic, non-overlapping chunks from the extracted text. Prefer heading and paragraph boundaries, then sentence or whitespace boundaries when a block exceeds the limit. Hard-cap each chunk at 4,000 Unicode code points, even when the input has no convenient split point. Store zero-based ordinals and inclusive-start, exclusive-end offsets in Unicode code points. Each chunk's stored text must equal its exact extracted-text slice. The parent Source digest and origin, together with the chunk offsets, provide provenance.

### Search, embeddings, and retention

- Implement the existing `search_evidence` tool behind the registry. Derive Workspace and Run from trusted context. Resolve the Run's Study and intersect its pinned Source IDs with current, unexpired `READY` Sources in that Study and any caller-supplied `source_ids` filter. Apply the resulting scope to both ranking methods before limiting results. Treat absent or empty pins as zero hits. Return existing hit fields, including Source Chunk text and offsets, under the current tool limits.
- Use the existing PostgreSQL full-text index and query configuration for the baseline. In hybrid mode, rank eligible candidates by full-text relevance and cosine similarity, then combine ranks using reciprocal rank fusion with a stable Source Chunk ID tie-break. Apply `k` to the fused results. Keep retrieval on PostgreSQL and pgvector. [Retrieval decision](../../planning/02_RESEARCH_AND_DECISIONS.md#adr-005-evidence-retrieval--postgres-fts--pgvector-hybrid-with-rrf-no-separate-vector-db-no-reranker-in-p0)
- Make ingestion independent of the embed tier. `READY` means the Source Chunks are committed and full-text searchable. Retry embeddings separately and backfill from stored Source Chunks. Ingestion embedding is Source-scoped and can run before any Run exists. Query embedding uses the calling Run's gateway accounting.
- Use one verified, compatible embedding space for indexing and querying, with the agreed `gemini-embedding-2` 768-dimensional output. Validate the expected batch count and vector dimensions before storing or querying vectors. Only compatible routes may supply vectors. Use full-text search for the entire eligible corpus whenever hybrid is disabled, any eligible chunk lacks a compatible vector, or query embedding is unavailable. Enabling hybrid permits the configured provider to receive the extracted chunk text and search queries required for the embedding call. Keep raw uploads, unrelated Study data, and evidence text out of logs and provider diagnostics.
- Expire Sources 30 days after `Source.created_at`, including pending and failed Sources and Sources pinned to an Active Run. Exclude expired Sources from retrieval and purge the Source and its Source Chunks, remaining staged bytes, and ingestion request. Preserve Study Snapshot IDs, published Briefs, Claims, and Citation target metadata. A Citation to purged evidence is unresolved according to ADR 0002. [Retention policy](../../planning/06_CONTRACTS_AND_DATA.md#retention-nfr-8) · [Citation ADR](../../docs/adr/0002-preserve-briefs-after-source-deletion.md)
- Verify the real Evidence Analyst search seam with the registry and a persisted Run. Wiring real retrieval into a durable Run workflow requires reference-only search checkpoints and scoped rehydration, so copied Source text cannot outlive its Source in Run state.

## Testing Decisions

Use the authenticated Source API, the real worker and PostgreSQL storage, and the existing tool registry as the main verification seams. Use controlled fetch and embedding dependencies for deterministic integration checks. Reuse the Run dispatch and lease-recovery tests as prior art for queue failure coverage.

| Area | Required evidence |
| --- | --- |
| Intake and extraction | URL HTML, direct PDF and text, and PDF/TXT/Markdown uploads become searchable. Verify digests, origin, exact offsets with English and Bangla text, stable chunk order, and the hard cap. Unsupported or empty extractions and same-Study duplicates reach `FAILED` without partially published chunks. |
| Defensive fetch and activation | Exercise the existing URL fetch policy with controlled fixtures. Verify the E16 ingestion checks for inert document instructions and safe policy-block audit metadata. Full E16 verification requires durable Evidence Analyst Run activation, which is outside this implementation. Verify disabled intake returns `503` without writes and shared workers support or filter the ingestion kind before enabling it. |
| Dispatch and recovery | Interrupt dispatch after queue enqueue, repeat a job, lose a worker lease, and exhaust retries. Check logical job deduplication, fenced writes, terminal status, staging cleanup, and both orderings of deletion or expiry racing ingestion. |
| Pinned search | Invoke the real tool through the registry using a persisted Run. Cover foreign Workspaces, a different Study in the same Workspace, optional filters, missing pins, Sources added or made ready after Run creation, and deleted or expired pinned Sources. Validate schema, stable ordering, `k`, and exact text and offsets. |
| Embedding and fallback | Verify a live 768-dimensional embed route works for both indexing and querying. Exercise disabled hybrid, missing or incompatible vectors, provider unavailability, and backfill. Check that the complete eligible corpus remains available to full-text search during those conditions. |
| Retention | Exercise the 30-day boundary on pending, ready, and failed Sources, including a pinned Source in an Active Run. Verify Source and staging removal and preservation of the published Brief, Claims, and unresolved Citation metadata. |
| Retrieval quality | Check in 20 labeled queries spanning English and Bangla. Run full-text and hybrid search on the same corpus, eligible Source Chunks, and labels. Report both mean recall@8 scores and require hybrid to score strictly higher before BE-06 closes. |

[Tool schema](../../contracts/agent/tools.schema.json) · [Offset and snapshot contracts](../chunk-2-database-foundation/spec.md) · [Chunk 4 Run contract](../chunk-4-run-lifecycle-and-live-events/spec.md) · [Evaluation cases](../../planning/08_EVALUATION_AND_DEMO.md)

## Out of Scope

- LIVE or LOCAL Run activation, real-evidence checkpoint integration in the product Run worker, and production Brief publishing or Citation read APIs.
- OCR, browser-rendered pages, table-specific extraction, and agent-initiated URL fetching.
- A separate vector database, reranking, and ML-07's 40-query evaluation of contextual headers with a paired confidence interval.

## Further Notes

- BE-01 database support is on `main`. The AI-02 embed interface exists, and the compatible LIVE route still requires verification and coordination with Samprity. This dependency gates hybrid search and BE-06 completion. [Database spec](../chunk-2-database-foundation/spec.md) · [Implementation tracker](../../planning/team/PANTHA_IMPLEMENTATION_TRACKER.md#5-evidence-retrieval)
- Coordination with Sazid is required before enabling ingestion in a shared environment. [Engineering and deployment policy](../../planning/07_ENGINEERING_AND_DEPLOYMENT.md#6-security--threat-model) · [Worker activation gate](../../docs/source-ingestion-handoff.md#4-worker-job-kind-prerequisite-activation-gate)

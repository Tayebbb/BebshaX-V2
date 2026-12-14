# 07: Verify the first full-text release in staging

**What to build:** Verify that staging supports Source intake, ingestion, and Run-scoped full-text search with embeddings disabled. See the [Chunk 5 spec](../spec.md).

**Blocked by:** [03: Ingest PDFs from uploads and URLs](03-ingest-pdfs-from-uploads-and-urls.md), [06: Expire Sources after 30 days](06-expire-sources-after-30-days.md)

**Status:** ready-for-human

- [ ] Verify disabled intake returns `503 UNAVAILABLE` without Source, staging, or dispatch writes in staging.
- [ ] Coordinate with Sazid and record that all active staging workers handle or filter out `source.ingest` and at least one worker can process it. Enable staging intake and dispatch only after verifying worker compatibility and obtaining any required staging access.
- [ ] With embeddings disabled, exercise representative uploads and URLs through the authenticated API and worker. Confirm ready and failed outcomes, staging cleanup, and a full-text search through the registry against a persisted Run.
- [ ] Record staging smoke results and any remaining rollout blockers. Production enablement requires its own worker activation check.

## Comments

### Local PostgreSQL smoke

With `EVIDENCE_EMBEDDINGS_ENABLED=false`, the four integration modules below and both Source intake API unit modules passed, **26 passed in 4.13s**. The tests use a test signing key for authenticated API requests, disposable PostgreSQL databases, the PostgreSQL queue, and the actual `source.ingest` worker. URL fixtures use controlled DNS and HTTP responses in-process.

- `test_source_ingestion.py` confirmed valid file and URL requests each returned `503 UNAVAILABLE` with intake disabled. Dispatch reconciliation returned `0`. The isolated database had zero rows in `source`, `source_staged_upload`, `source_ingestion_request`, and `jobs`. With intake enabled, text and Markdown became `READY`, blank text became `FAILED` with zero chunks, staged bytes were removed on both outcomes, and dispatch retry reused the same queue job.
- `test_url_source_ingestion.py` and `test_pdf_source_ingestion.py` covered `202` intake, `READY` for HTML/text URLs and readable uploaded/fetched PDFs, `FAILED` for blank, unreadable, blocked or unsupported content, no partial chunks for failures, staged PDF byte cleanup, and exact extracted text offsets.
- `test_evidence_search.py` called `search_evidence` via the registered Evidence Analyst tool with a persisted Run. Full-text search returned the pinned Bangla/English chunk at offsets `4012–4033` and excluded ineligible Sources.

### Pending staging verification

The Render blueprint describes a FAKE-mode web service with an embedded PostgreSQL worker and Neon storage. The staging `/healthz` probe could not resolve the host from this session. The deployed revision, active worker inventory, and staging behavior remain unverified. Completion requires approved staging access, a scoped database connection, a staging Firebase test identity, and Sazid’s confirmation of the active queue consumers.

1. Use the candidate deployment with `SOURCE_INGESTION_ENABLED=false` and `EVIDENCE_EMBEDDINGS_ENABLED=false`. With a test Workspace and Study, submit valid URL JSON and a valid multipart file to `POST /v1/studies/{id}/sources`. Require `503 UNAVAILABLE` for both. Compare before and after row counts for the Study in `source`, `source_ingestion_request`, `source_staged_upload`, and `jobs` (`payload->>'study_id'`).
2. Have Sazid confirm the revision and supported kinds for each process consuming the staging queue. Each worker must support `source.ingest` or exclude it from its claim filter, and at least one must process it. After that check, an authorized operator can set `SOURCE_INGESTION_ENABLED=true` for intake and dispatch. Keep `EVIDENCE_EMBEDDINGS_ENABLED=false`.
3. Submit text, Markdown and PDF uploads, controlled public HTML, text and PDF URLs, and a blank or unreadable fixture. Expect `202`, then poll `GET /v1/studies/{id}/sources` for `READY` or `FAILED`. Verify one `source.ingest` job per Source, staged byte cleanup on both terminal outcomes, zero chunks for failures, and expected text and offsets for successful Sources.
4. Create a Run after the successful Sources are ready. With the candidate revision and scoped staging database access, call `ToolRegistry.call("search_evidence", {"query": "<fixture term>", "k": 8}, Scope(workspace_id, run_id), node="evidence_analyst")` with `PostgresEvidenceSearch` registered and embeddings disabled. Require the expected pinned Source hits and offsets. Use this registry call directly because the durable Run flow still uses fixture retrieval.
5. Record the candidate revision, flags, worker inventory, safe fixture IDs, and observed results in this issue. Make a separate worker compatibility and activation decision for production.

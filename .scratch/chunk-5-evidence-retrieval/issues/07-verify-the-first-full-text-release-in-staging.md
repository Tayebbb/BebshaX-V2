# 07: Verify the first full-text release in staging

**What to build:** Verify that staging supports Source intake, ingestion, and Run-scoped full-text search with embeddings disabled. See the [Chunk 5 spec](../spec.md).

**Blocked by:** [03: Ingest PDFs from uploads and URLs](03-ingest-pdfs-from-uploads-and-urls.md), [06: Expire Sources after 30 days](06-expire-sources-after-30-days.md)

**Status:** ready-for-agent

- [ ] Verify disabled intake returns `503 UNAVAILABLE` without Source, staging, or dispatch writes.
- [ ] Coordinate with Sazid and record that all active staging workers handle or filter out `source.ingest` and at least one worker can process it. Enable staging intake and dispatch only after verifying worker compatibility and obtaining any required staging access.
- [ ] With embeddings disabled, exercise representative uploads and URLs through the authenticated API and worker. Confirm ready and failed outcomes, staging cleanup, and a full-text search through the registry against a persisted Run.
- [ ] Record staging smoke results and any remaining rollout blockers. Production enablement requires its own worker activation check.

# 01: Ingest a text upload

**What to build:** A Study owner can submit a TXT or Markdown upload through the authenticated Source API and see it become `READY` with readable, citable Source Chunks. See the [Chunk 5 spec](../spec.md).

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

- [ ] With intake enabled in the test environment, an accepted upload returns `202` and durably stores a `PENDING` Source, its staged bytes, and its ingestion request. Preserve the existing authorization, upload limits, and duplicate-upload response.
- [ ] Dispatch `source.ingest` with the stable per-Source idempotency key. Repeating dispatch after enqueue reuses the same logical job.
- [ ] Extract text deterministically and commit chunks, Source metadata, `READY`, and staged-upload cleanup together. A repeated job leaves one set of chunks and one terminal state.
- [ ] Verify zero-based chunk ordinals, exact inclusive-start and exclusive-end Unicode offsets in English and Bangla text, and the 4,000-code-point cap. Prefer headings and paragraphs for non-overlapping splits. Preserve the original byte digest on the Source.
- [ ] Verify the existing Source read endpoints show the result. An upload with no readable text reaches `FAILED` with a safe error and leaves no staged bytes or partially searchable chunks.

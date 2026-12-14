# 08: Add hybrid search with full-text fallback

**What to build:** The Evidence Analyst can use hybrid search over a Run's eligible Source Chunks, with full-text results still available during embedding outages and backfill. See the [Chunk 5 spec](../spec.md).

**Blocked by:** [05: Search a Run's pinned Sources with full-text search](05-search-a-runs-pinned-sources-with-full-text-search.md)

**Status:** ready-for-human

- [x] Backfill and retry embeddings from already searchable Source Chunks with Source-scoped ingestion. The query path uses the calling Run's gateway accounting. Embedding failures leave the Source `READY`.
- [x] Restrict indexing and querying to the configured `gemini-embedding-2` route with explicit 768-dimensional output. Validate exact batch counts and finite usable vectors. Verify both paths with controlled embeddings.
- [ ] Coordinate LIVE verification with Samprity before activation.
- [x] Apply the same pinned Source scope to both rankers. Fuse PostgreSQL full-text and pgvector cosine ranks with reciprocal rank fusion, a stable Source Chunk ID tie-break, and the existing `k` limit.
- [x] Fall back to full-text over the entire eligible corpus when hybrid is disabled, any eligible chunk lacks a compatible vector, or query embedding is unavailable. Cover backfill and provider failure through the real registry tool.
- [x] Send the configured provider only the extracted chunk text and queries required for embedding. Keep raw uploads, unrelated Study data, and evidence text out of application logs and provider diagnostics.


## LIVE verification handoff

Development is delivered. LIVE verification and activation remain open.

`EVIDENCE_EMBEDDINGS_ENABLED` defaults to off. The worker can process `source.embed` jobs after the activation decision. Confirm the inventory of queue consumers before enabling dispatch in a shared environment.

With Samprity's approval, verify in a scoped test environment using synthetic English and Bangla fixture text, `BEBSHAX_GEMINI_EMBED_MODEL=gemini-embedding-2`, and a securely configured `GEMINI_API_KEY`. Exercise the real Source embedding worker and the real `search_evidence` registry adapter with the calling Run context and `PostgresRunCallRecorder`. Confirm exact response counts, the `gemini-embedding-2:768` space on persisted chunks, finite 768-component vectors, and a `hybrid` ranking observation. Record only model, dimension, batch size, ranking path, and outcome. The durable FAKE Run flow continues to use fixture retrieval.

No LIVE provider request or activation has been performed. Issue 09 can exercise its evaluation mechanics with controlled vectors while the official quality gate awaits verified LIVE results.

# 08: Add hybrid search with full-text fallback

**What to build:** The Evidence Analyst can use hybrid search over a Run's eligible Source Chunks, with full-text results still available during embedding outages and backfill. See the [Chunk 5 spec](../spec.md).

**Blocked by:** [05: Search a Run's pinned Sources with full-text search](05-search-a-runs-pinned-sources-with-full-text-search.md)

**Status:** ready-for-agent

- [ ] Backfill and retry embeddings from already searchable Source Chunks with Source-scoped ingestion. The query path uses the calling Run's gateway accounting. Embedding failures leave the Source `READY`.
- [ ] Use a compatible `gemini-embedding-2` 768-dimensional space for indexing and querying. Validate batch count and vector dimensions, and restrict routes to that embedding space. Verify the behavior with controlled embeddings and coordinate LIVE verification with Samprity before activation.
- [ ] Apply the same pinned Source scope to both rankers. Fuse PostgreSQL full-text and pgvector cosine ranks with reciprocal rank fusion, a stable Source Chunk ID tie-break, and the existing `k` limit.
- [ ] Fall back to full-text over the entire eligible corpus when hybrid is disabled, any eligible chunk lacks a compatible vector, or query embedding is unavailable. Cover backfill and provider failure through the real registry tool.
- [ ] Send the configured provider only the extracted chunk text and queries required for embedding. Keep raw uploads, unrelated Study data, and evidence text out of application logs and provider diagnostics.

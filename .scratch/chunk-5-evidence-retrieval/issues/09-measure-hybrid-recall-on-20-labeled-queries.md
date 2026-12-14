# 09: Measure hybrid recall on 20 labeled queries

**What to build:** A reviewer can reproduce the BE-06 comparison between hybrid and full-text search and verify whether hybrid meets the agreed retrieval quality gate. See the [Chunk 5 spec](../spec.md).

**Blocked by:** [08: Add hybrid search with full-text fallback](08-add-hybrid-search-with-full-text-fallback.md)

**Status:** ready-for-human

- [x] Check in 20 English and Bangla queries with relevant Source Chunk labels and enough corpus and configuration information to reproduce the comparison.
- [ ] Evaluate full-text and hybrid with the same eligible Source Chunks, label set, and `k = 8`. Confirm the hybrid run exercised hybrid ranking using the verified compatible embedding path.
- [ ] Report both mean recall@8 scores, the measured difference, and reproduction steps. Hybrid must score strictly higher before BE-06 closes. If it does not, record the result and leave the quality gate open.


The controlled PostgreSQL run exercised both rankings across all 20 queries with the same pinned Source Chunks and labels. Full-text mean recall@8 was 0.25, hybrid mean recall@8 was 0.50, and the difference was +0.25. The verified LIVE Gemini benchmark remains pending. See the [benchmark and reproduction steps](../../../evals/be06/README.md).

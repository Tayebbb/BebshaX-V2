# 06: Browse, inspect, and remove Sources

**What to build:** A user can browse a Study’s existing Sources, inspect the exact text and offsets of a Source Chunk, and remove a Source without losing a published Brief. See the [Chunk 3 spec](../spec.md).

**Blocked by:** [03: Create and browse Studies](03-create-and-browse-studies.md)

**Status:** ready-for-agent

**Task:** BE-03 · **Reviewer:** Tayeb

- [ ] Source lists return ingestion status and safe failure details. Pagination follows the shared order and limit rules, with stable timestamp ties and `422` for malformed or wrong-Study cursors.
- [ ] Chunk detail returns the stored text and offsets. A Chunk paired with a sibling Source returns the same `404` as a missing or foreign resource. Own and DEMO Source reads work through the HTTP routes.
- [ ] Source DELETE returns `204` when allowed and removes its Chunks. Preserve existing Briefs, Claims, and Citation target IDs per ADR 0002. Verify the result with stored records.
- [ ] Source DELETE locks its parent Study through the active Run check and returns `409 INVALID_STATE` while that Study has an active Run. Verify `403 READ_ONLY_WORKSPACE` for DEMO and indistinguishable foreign and missing `404` responses.
- [ ] Document list validation responses and verify contract lint and frontend TypeScript and MSW generation.

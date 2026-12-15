# 06: Browse, inspect, and remove Sources

**What to build:** A user can browse a Study’s existing Sources, inspect the exact text and offsets of a Source Chunk, and remove a Source without losing a published Brief. See the [Chunk 3 spec](../spec.md).

**Blocked by:** [03: Create and browse Studies](03-create-and-browse-studies.md)

**Status:** resolved

**Task:** BE-03 · **Reviewer:** Tayeb

- [x] Source lists return ingestion status and safe failure details. Pagination follows the shared order and limit rules, with stable timestamp ties and `422` for malformed or wrong-Study cursors.
- [x] Chunk detail returns the stored text and offsets. A Chunk paired with a sibling Source returns the same `404` as a missing or foreign resource. Own and DEMO Source reads work through the HTTP routes.
- [x] Source DELETE returns `204` when allowed and removes its Chunks. Preserve existing Briefs, Claims, and Citation target IDs per ADR 0002. Verify the result with stored records.
- [x] Source DELETE locks its parent Study through the active Run check and returns `409 INVALID_STATE` while that Study has an active Run. Verify `403 READ_ONLY_WORKSPACE` for DEMO and indistinguishable foreign and missing `404` responses.
- [x] Document list validation responses and verify contract lint and frontend TypeScript and MSW generation.

## Comments

Resolved on integration branch pantha/chunk-3 (commit 8cc3442fe418e115d2c8b37fe8f92b063b8e3a2d). Unit tests (336 passed) and contract checks passed; PostgreSQL integration tests require Docker/Postgres in CI.

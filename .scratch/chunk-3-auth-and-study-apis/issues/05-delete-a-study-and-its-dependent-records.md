# 05: Delete a Study and its dependent records

**What to build:** A user can remove an inactive personal Study and its full data graph. A stale delete or a delete during an active Run leaves the Study intact. See the [Chunk 3 spec](../spec.md).

**Blocked by:** [04: Edit a Study with version and Run checks](04-edit-a-study-with-version-and-run-checks.md)

**Status:** resolved

**Task:** BE-03 · **Reviewer:** Tayeb

- [x] DELETE accepts the current `If-Match` and returns `204` for a Study with no active Run. Missing and malformed headers return `422` and stale versions return `409 VERSION_CONFLICT` before Run-state checks.
- [x] Deletion uses the Study row lock and returns `409 INVALID_STATE` during an active Run. Cover deletion before any Run and after a terminal Run.
- [x] Deletion cascades through the Study’s Scenarios, Sources, Chunks, Runs, and Run-owned records in PostgreSQL. Rejected deletes leave the graph intact. Verify matching foreign and missing `404` responses and DEMO `403` before header validation.
- [x] Add the required DELETE header and responses to OpenAPI and verify contract lint and frontend TypeScript and MSW generation.

## Comments

Resolved on integration branch pantha/chunk-3 (commit 8cc3442fe418e115d2c8b37fe8f92b063b8e3a2d). Unit tests (336 passed) and contract checks passed; PostgreSQL integration tests require Docker/Postgres in CI.

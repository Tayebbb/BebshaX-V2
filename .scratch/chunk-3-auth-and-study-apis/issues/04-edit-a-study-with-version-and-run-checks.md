# 04: Edit a Study with version and Run checks

**What to build:** A Study editor can save changes using the version they opened. The API rejects stale writes and protects the Study inputs that an active or past Run depends on. See the [Chunk 3 spec](../spec.md).

**Blocked by:** [03: Create and browse Studies](03-create-and-browse-studies.md)

**Status:** resolved

**Task:** BE-03 · **Reviewer:** Tayeb

- [x] Browser clients can read `ETag`. PATCH accepts a positive integer in raw or quoted `If-Match`. After access checks, missing or malformed headers return `422` and a stale version returns `409 VERSION_CONFLICT` before Run-state checks.
- [x] Two simultaneous edits using the current version yield one success and one version conflict. A successful edit changes the version exactly once and returns the new matching `ETag`. Hold the Study row lock across checks and writes, with the lock protocol documented for BE-04.
- [x] An active Run blocks every PATCH. With only past Runs, the presence of `lang`, `persona_pack`, or `scenarios` returns `409 INVALID_STATE`, even when values match. Before any Run, Scenario replacement is atomic with new IDs and ordered positions.
- [x] A supplied `market` replaces the object, `context: null` clears context, omitted fields keep their values, and an empty edit returns `422`. Verify standard validation, foreign and missing `404` responses, and DEMO `403` before validation.
- [x] Update the PATCH contract and positive-integer header grammar. Verify contract lint and frontend TypeScript and MSW generation.

## Comments

Resolved on integration branch pantha/chunk-3 (commit 8cc3442fe418e115d2c8b37fe8f92b063b8e3a2d). Unit tests (336 passed) and contract checks passed; PostgreSQL integration tests require Docker/Postgres in CI.

# 07: Attach a URL Source with durable handoff

**What to build:** A user can submit a URL and see a `PENDING` Source in the Study once intake is enabled. Shared environments keep intake disabled until BE-06 can process accepted submissions. See the [Chunk 3 spec](../spec.md).

**Blocked by:** [06: Browse, inspect, and remove Sources](06-browse-inspect-and-remove-sources.md)

**Status:** resolved

**Task:** BE-03 · **Reviewer:** Tayeb

- [x] Valid HTTP(S) submissions, including on a Study with an active Run, return `202` only after the scoped Source and its ingestion request commit together. A failed write leaves neither record. URL title handling follows the plain-text rules, with a safe fallback when omitted.
- [x] Invalid URLs, schemes, and fields return `422 VALIDATION_FAILED`. DEMO and foreign requests follow the standard access rules before payload validation or persistence.
- [x] Valid requests receive `503 UNAVAILABLE` with no writes while intake is disabled. The test path exercises both disabled and enabled intake. Source and Study deletion remove outstanding ingestion requests.
- [x] Document the BE-06 handoff, including a stable per-Source queue key, worker existence checks, asynchronous fetch-policy and duplicate-content failures, and the prerequisite that active workers can handle or skip the Source job kind. Review activation with Sazid.
- [x] Update Source POST examples and responses for durable acceptance, asynchronous policy outcomes, and disabled intake. Verify contract lint and frontend TypeScript and MSW generation.

## Comments

Resolved on integration branch pantha/chunk-3 (commit 8cc3442fe418e115d2c8b37fe8f92b063b8e3a2d). Unit tests (336 passed) and contract checks passed; PostgreSQL integration tests require Docker/Postgres in CI.

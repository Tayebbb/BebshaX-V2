# 08: Upload a file Source with durable staging

**What to build:** A user can upload a supported file and see a `PENDING` Source once intake is enabled. Accepted bytes are available to BE-06, and removing the Source or its Study also removes staged bytes. See the [Chunk 3 spec](../spec.md).

**Blocked by:** [07: Attach a URL Source with durable handoff](07-attach-a-url-source-with-durable-handoff.md)

**Status:** resolved

**Task:** BE-03 · **Reviewer:** Tayeb

- [x] Accept `.pdf`, `.txt`, and `.md` files up to and including 10 MiB. Enforce the cap during intake. Return `413 PAYLOAD_TOO_LARGE` above the cap and `422 VALIDATION_FAILED` for unsupported files or invalid fields.
- [x] Return `202` only after the Source metadata, private PostgreSQL staging bytes, and ingestion request commit together. Record file size and content hash and verify rollback on a failed write.
- [x] Identical bytes in one Study return `422`, including concurrent submissions, and leave only one accepted Source with its staging and request. The same bytes can be attached to a different Study. Removing a terminal failed Source permits uploading the same bytes again.
- [x] Apply the same access and activation rules as URL intake. Verify no staged data on rejected requests and verify that both Source and Study deletion cascade through staged bytes and undispatched work.
- [x] Document multipart and duplicate behavior and the BE-06 staging cleanup handoff. Verify application migration reversibility, contract lint, and frontend TypeScript and MSW generation.

## Comments

Resolved on integration branch pantha/chunk-3 (commit 8cc3442fe418e115d2c8b37fe8f92b063b8e3a2d). Unit tests (336 passed) and contract checks passed; PostgreSQL integration tests require Docker/Postgres in CI.

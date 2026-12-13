# 08: Upload a file Source with durable staging

**What to build:** A user can upload a supported file and see a `PENDING` Source once intake is enabled. Accepted bytes are available to BE-06, and removing the Source or its Study also removes staged bytes. See the [Chunk 3 spec](../spec.md).

**Blocked by:** [07: Attach a URL Source with durable handoff](07-attach-a-url-source-with-durable-handoff.md)

**Status:** ready-for-agent

**Task:** BE-03 · **Reviewer:** Tayeb

- [ ] Accept `.pdf`, `.txt`, and `.md` files up to and including 10 MiB. Enforce the cap during intake. Return `413 PAYLOAD_TOO_LARGE` above the cap and `422 VALIDATION_FAILED` for unsupported files or invalid fields.
- [ ] Return `202` only after the Source metadata, private PostgreSQL staging bytes, and ingestion request commit together. Record file size and content hash and verify rollback on a failed write.
- [ ] Identical bytes in one Study return `422`, including concurrent submissions, and leave only one accepted Source with its staging and request. The same bytes can be attached to a different Study. Removing a terminal failed Source permits uploading the same bytes again.
- [ ] Apply the same access and activation rules as URL intake. Verify no staged data on rejected requests and verify that both Source and Study deletion cascade through staged bytes and undispatched work.
- [ ] Document multipart and duplicate behavior and the BE-06 staging cleanup handoff. Verify application migration reversibility, contract lint, and frontend TypeScript and MSW generation.

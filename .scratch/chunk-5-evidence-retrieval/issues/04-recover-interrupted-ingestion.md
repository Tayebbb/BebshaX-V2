# 04: Recover interrupted ingestion

**What to build:** A Study owner sees a durable Source outcome when ingestion is interrupted, and a late worker leaves deleted evidence absent. See the [Chunk 5 spec](../spec.md).

**Blocked by:** [01: Ingest a text upload](01-ingest-a-text-upload.md)

**Status:** ready-for-agent

- [ ] Recover pending dispatches through the existing queue patterns. A restart after enqueue and before recording `DISPATCHED` produces one logical ingestion job.
- [ ] Retry temporary failures using the queue policy. Keep staged bytes available for retries and remove them with the terminal Source transition.
- [ ] Reconcile exhausted jobs to `FAILED` with a safe error and no partial chunks, including when the final attempt dies before its failure handler runs.
- [ ] Check scoped Source existence before starting work and at commit. Fence terminal writes against stale leases and already-terminal Sources. Verify both orderings of deletion racing ingestion and verify that a retry leaves a single published result.

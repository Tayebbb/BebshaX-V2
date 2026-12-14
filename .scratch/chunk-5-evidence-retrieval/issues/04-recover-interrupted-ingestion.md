# 04: Recover interrupted ingestion

**What to build:** A Study owner sees a durable Source outcome when ingestion is interrupted, and a late worker leaves deleted evidence absent. See the [Chunk 5 spec](../spec.md).

**Blocked by:** [01: Ingest a text upload](01-ingest-a-text-upload.md)

**Status:** resolved

- [x] Recover pending dispatches through the existing queue patterns. A restart after enqueue and before recording `DISPATCHED` produces one logical ingestion job.
- [x] Retry temporary failures using the queue policy. Keep staged bytes available for retries and remove them with the terminal Source transition.
- [x] Reconcile exhausted jobs to `FAILED` with a safe error and no partial chunks, including when the final attempt dies before its failure handler runs.
- [x] Check scoped Source existence before starting work and at commit. Fence terminal writes against stale leases and already-terminal Sources. Verify both orderings of deletion racing ingestion and verify that a retry leaves a single published result.

## Comments

Verified with 28 PostgreSQL integration and worker unit tests. The recovery tests cover a restart after the final lease expires, a temporary write failure followed by one published result, a stale worker resuming after lease recovery, and deletion on either side of the worker commit. Ruff and mypy passed for the changed code.

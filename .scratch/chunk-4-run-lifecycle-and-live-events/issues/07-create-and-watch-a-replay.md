# 07: Create and watch a Replay

**What to build:** A user can create a read-only Replay from a complete terminal recording and watch it at their own speed. Playback does not occupy the Workspace’s active slot once the copy is saved. See the [Chunk 4 spec](../spec.md).

**Blocked by:** [05: Recover a Run after worker failure](05-recover-a-run-after-worker-failure.md), [06: Follow and resume a Run’s event stream](06-follow-and-resume-a-runs-event-stream.md)

**Status:** resolved

- [x] Create a queued Replay of a complete terminal `LIVE`, `LOCAL`, or `FAKE` Run, including published, failed, and cancelled outcomes. Return `201` with its initial `ETag` and `last_seq = 0`. Preserve the same Study, pinned inputs, source link, and source mode and degraded provenance. Exact retries return the original result.
- [x] Reject active sources, nested Replay, and missing or incomplete recordings with `409 INVALID_STATE`. Reject approving or cancelling a Replay, including while queued. Enforce Workspace scope, DEMO write rules, general request limits, and the active slot. New Replay does not count toward the execution quota.
- [x] Copy the recording and recorded terminal outcome durably without model calls. Preserve sequence numbers, types, nodes, payloads, and relative timing. Rewrite only the agreed envelope fields. Keep preparation events out of the copied recording. Release the active slot once the copy is durable, or when preparation exhausts its retries and reaches terminal failure.
- [x] Watch from offset `0` or reconnect from a cursor. Two viewers can choose independent positive playback speeds. Quiet recording gaps still receive SSE heartbeats. Viewers can disconnect without blocking new Runs. `last_seq` reports the durable tail.

## Comments

Resolved on integration branch `pantha/chunk-4` (commit `6a7ea241cc42a79696644eb5cb5399446d24de2f`). Unit tests (453 passed) and contract checks (`contracts/validate.py`) passed; PostgreSQL integration tests and Docker-based checks require Docker/Postgres in CI.

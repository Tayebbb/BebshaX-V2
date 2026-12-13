# 04: Cancel a Run safely

**What to build:** A user can cancel a Run while it is waiting, queued, or executing, and see a durable outcome that frees the Workspace to start another Run. See the [Chunk 4 spec](../spec.md).

**Blocked by:** [03: Approve a Research Plan and finish a FAKE Run](03-approve-a-research-plan-and-finish-a-fake-run.md)

**Status:** resolved

- [x] Cancellation requires a matching `If-Match` and an `Idempotency-Key`. Return `202` with the updated Run and `ETag`. Exact retries return the stored accepted response. Stale new requests return `409 VERSION_CONFLICT` and terminal Runs return `409 INVALID_STATE` for a new cancellation with a current version.
- [x] A paused Run and an unstarted queued Run reach `CANCELLED` without another user action or a worker phase that exists only to unblock the Run. Delayed work cannot advance either Run. An executing Run records `cancel_requested` and stops at a checkpoint.
- [x] Verify both orderings of the publication race. If cancellation commits first, publication cannot commit. If publication commits first, a new cancellation returns `409 INVALID_STATE` with a current version. There is one terminal outcome.
- [x] Commit terminal status and final events together. Once cancellation completes, an authorized user can start another Run in the Workspace.

## Comments

Resolved on integration branch `pantha/chunk-4` (commit `6a7ea241cc42a79696644eb5cb5399446d24de2f`). Unit tests (453 passed) and contract checks (`contracts/validate.py`) passed; PostgreSQL integration tests and Docker-based checks require Docker/Postgres in CI.

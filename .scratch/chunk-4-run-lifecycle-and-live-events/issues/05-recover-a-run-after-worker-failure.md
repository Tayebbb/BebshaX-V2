# 05: Recover a Run after worker failure

**What to build:** A user’s accepted Run can recover from an interrupted dispatch or worker failure and still finish with a coherent history. An unrecoverable Run reaches a terminal outcome and frees its Workspace. See the [Chunk 4 spec](../spec.md).

**Blocked by:** [04: Cancel a Run safely](04-cancel-a-run-safely.md)

**Status:** resolved

- [x] Interrupt dispatch before queue enqueue and after enqueue commits. Recover the accepted Run with one job per required phase.
- [x] A worker that loses its lease cannot commit Run changes, events, or artifacts. A replacement worker reuses completed steps and appends each logical event at most once. Work whose result never committed can be retried.
- [x] Transient infrastructure failures use the queue retry path. Reconcile exhausted or cancelled jobs, including when the handler never ran. The affected Run reaches a durable terminal outcome with final events and releases its active slot.
- [x] Recovery checks that the scoped Run and its phase remain eligible. Late work cannot recreate deleted data or change terminal outcomes. Verify the resulting event sequence stays gapless.

## Comments

Resolved on integration branch `pantha/chunk-4` (commit `6a7ea241cc42a79696644eb5cb5399446d24de2f`). Unit tests (453 passed) and contract checks (`contracts/validate.py`) passed; PostgreSQL integration tests and Docker-based checks require Docker/Postgres in CI.

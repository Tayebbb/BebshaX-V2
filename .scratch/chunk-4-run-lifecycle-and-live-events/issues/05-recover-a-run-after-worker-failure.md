# 05: Recover a Run after worker failure

**What to build:** A user’s accepted Run can recover from an interrupted dispatch or worker failure and still finish with a coherent history. An unrecoverable Run reaches a terminal outcome and frees its Workspace. See the [Chunk 4 spec](../spec.md).

**Blocked by:** [04: Cancel a Run safely](04-cancel-a-run-safely.md)

**Status:** ready-for-agent

- [ ] Interrupt dispatch before queue enqueue and after enqueue commits. Recover the accepted Run with one job per required phase.
- [ ] A worker that loses its lease cannot commit Run changes, events, or artifacts. A replacement worker reuses completed steps and appends each logical event at most once. Work whose result never committed can be retried.
- [ ] Transient infrastructure failures use the queue retry path. Reconcile exhausted or cancelled jobs, including when the handler never ran. The affected Run reaches a durable terminal outcome with final events and releases its active slot.
- [ ] Recovery checks that the scoped Run and its phase remain eligible. Late work cannot recreate deleted data or change terminal outcomes. Verify the resulting event sequence stays gapless.


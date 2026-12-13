# 08: Expire Run recordings after 30 days

**What to build:** A user can still inspect an older Run after its recording expires and receives a clear error when requesting history that is no longer available. A Replay accepted before expiry has time to save its copy. See the [Chunk 4 spec](../spec.md).

**Blocked by:** [07: Create and watch a Replay](07-create-and-watch-a-replay.md)

**Status:** ready-for-agent

- [ ] Expire a terminal Run’s recording as a unit 30 days after it becomes terminal. Keep active recordings intact and preserve the Run snapshot, including after its recording expires.
- [ ] A new Replay of an expired source returns `409 INVALID_STATE`. An SSE request that needs expired history returns `410 Gone` before opening the stream. Document the expiry response in OpenAPI.
- [ ] Test both orderings of Replay acceptance and expiry. Expiry that wins prevents acceptance. A previously accepted Replay keeps its source recording available until its copy is durable or preparation reaches terminal failure. Expiry then proceeds normally.


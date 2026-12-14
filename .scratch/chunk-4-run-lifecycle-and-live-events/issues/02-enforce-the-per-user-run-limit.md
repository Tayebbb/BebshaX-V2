# 02: Enforce the per-user Run limit

**What to build:** A user can start up to five new Runs in a rolling hour and can retry an accepted start even after reaching that limit. See the [Chunk 4 spec](../spec.md).

**Blocked by:** [01: Start a FAKE Run and get a Research Plan](01-start-a-fake-run-and-get-a-research-plan.md)

**Status:** resolved

- [x] Count newly accepted executions across the user’s Workspaces. The sixth in a rolling hour returns `429 RATE_LIMITED` with `Retry-After`. A new execution is eligible once enough time has elapsed.
- [x] Concurrent requests near the limit cannot over-admit. Different users have independent limits.
- [x] Exact retries return their stored response before quota admission and do not consume a slot. Rejected requests consume no slot. The execution quota applies to new execution starts, leaving Replay under the general request limits and the Workspace’s active slot.

## Comments

Resolved on integration branch `pantha/chunk-4` (commit `6a7ea241cc42a79696644eb5cb5399446d24de2f`). Unit tests (453 passed) and contract checks (`contracts/validate.py`) passed; PostgreSQL integration tests and Docker-based checks require Docker/Postgres in CI.

# 01: Start a FAKE Run and get a Research Plan

**What to build:** A user can start a FAKE Run from a Study, find it in the Study’s Run history, and inspect its Research Plan once a worker has saved it and can resume it. See the [Chunk 4 spec](../spec.md).

**Blocked by:** None (can start immediately)

**Status:** resolved

- [x] An authorized create request returns `202` with a `PLANNING` Run and its initial `ETag`. The Study’s Run list uses newest-first cursor pagination, and the Run snapshot exposes status, plan, usage, node states, and `last_seq`.
- [x] Run endpoints return `404` for another Workspace’s resources and reject DEMO writes with `403 READ_ONLY_WORKSPACE`. Concurrent starts on different Studies in one Workspace allow one Active Run. The other returns `409 ACTIVE_RUN_EXISTS`. Separate Workspaces can start independently.
- [x] An exact create retry within 24 hours returns the original status, body, and `ETag`, including after the Run advances. Concurrent matching requests accept once. Conflicting key reuse returns `409 INVALID_STATE`, and the key can be used again after expiry.
- [x] Capture the Study Snapshot, seed, validated budget, selected Persona Pack version, and the IDs of `READY` Sources at acceptance. Use versioned, explicitly labeled FAKE fixtures for `usa` and `bn_in_proxy` with synthetic fixture provenance. Later changes to the Study or its Sources do not change the accepted inputs.
- [x] Preserve the `LIVE` default. Explicit `FAKE` works in test and staging. Unavailable modes or missing fixture packs return `503 UNAVAILABLE` before creating a Run. Deterministic policy refusal returns `422 POLICY_REFUSED` before acceptance. A worker classifier refusal records `FAILED_POLICY` with its terminal event.
- [x] Commit the accepted Run, stored API result, and pending planning command together. Retrying dispatch across a queue commit produces one planning job. A worker releases the job at approval and exposes `AWAITING_APPROVAL` and `plan.ready` only once the plan and checkpoint are durable. Persist C-02 events with gapless per-Run sequence numbers.

## Comments

Resolved on integration branch `pantha/chunk-4` (commit `6a7ea241cc42a79696644eb5cb5399446d24de2f`). Unit tests (453 passed) and contract checks (`contracts/validate.py`) passed; PostgreSQL integration tests and Docker-based checks require Docker/Postgres in CI.

# 03: Persist a Run and pin its inputs

**Status:** resolved

**Blocked by:** [01: Persist a Study in an isolated Workspace](01-persist-study-in-isolated-workspace.md)

**What to build:** Persist a Run with the Study Snapshot and concrete Persona Pack version it uses, together with the records later used for Run Steps, Run Events, and API idempotency. See the [BE-01 spec](../spec.md).

- [x] Extend `0001_baseline` and its models with Runs, Run Steps, Run Events, API idempotency, and Persona Pack versions. Verify that later Study edits and activation of a newer pack leave the original Run’s pinned inputs intact.
- [x] Enforce distinct pack versions and at most one active version per pack identifier. Verify that `usa` and `bn_in_proxy` can each have an active version at the same time.
- [x] Verify the one-active-Run constraint across different Studies in one Workspace, same-Study replay ancestry, and an initial event sequence of zero. Preserve `(run_id, seq)` as the Run Event key.
- [x] Keep idempotency keys unique per Workspace and require the owning Study to match that Workspace. Verify that Study deletion purges its stored responses.
- [x] Leave Run transitions, event sequence allocation, response replay, and expiration to BE-04 and BE-05.

# 03: Approve a Research Plan and finish a FAKE Run

**What to build:** A user can approve or edit the Research Plan they reviewed. A fresh worker resumes the Run and completes the FAKE execution with a durable, labeled result. See the [Chunk 4 spec](../spec.md).

**Blocked by:** [01: Start a FAKE Run and get a Research Plan](01-start-a-fake-run-and-get-a-research-plan.md)

**Status:** resolved

- [x] Approve using the plan version shown in `plan.ready`, a matching `If-Match`, and an `Idempotency-Key`. Preserve the version for an unchanged plan and increment it for an edit. Stale versions return `409 VERSION_CONFLICT`, invalid edits return `422 VALIDATION_FAILED`, and approval in an ineligible state returns `409 INVALID_STATE`.
- [x] Commit the approved plan, `QUEUED` transition, stored API result, and pending resume command together. An exact approval retry returns the original `202`, body, and `ETag`, even after the Run version advances.
- [x] A worker that did not plan the Run resumes from the saved checkpoint using the approved plan and pinned inputs. Verify that approval immediately after `plan.ready` reaches execution and that a resumed step cannot put the Run back into `AWAITING_APPROVAL`.
- [x] Persist usage across planning and execution. Enforce cumulative call and token budgets across worker restarts. FAKE spend reports zero, and budget exhaustion reaches a durable `BUDGET_EXCEEDED` outcome with its terminal event.
- [x] The authenticated API and real worker complete a FAKE Run through `RUNNING` and `VERIFYING` to `PUBLISHED`. Persist completed steps, final events, and the labeled FAKE Brief referenced by `brief.published`. Production publication rules and read endpoints belong to BE-07.

## Comments

Resolved on integration branch `pantha/chunk-4` (commit `6a7ea241cc42a79696644eb5cb5399446d24de2f`). Unit tests (453 passed) and contract checks (`contracts/validate.py`) passed; PostgreSQL integration tests and Docker-based checks require Docker/Postgres in CI.

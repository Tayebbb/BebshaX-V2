# 03: Run lifecycle, Research Plan approval, and SSE stream contracts

**What to build:** Add end-to-end Run execution lifecycle contracts—starting Runs with optional seed and budget overrides, inspecting Run snapshots, approving or editing a Research Plan, cancelling, replaying terminal Runs, and streaming resumable live `RunEvent` updates over SSE—directly reusing the existing `C-02` `ResearchPlan` and `RunEvent` schemas.

**Blocked by:** 02: Study, Scenario, and Source ingestion contracts

**Status:** ready-for-agent

- [ ] Run creation (`POST /v1/studies/{id}/runs`), paginated listing (`GET /v1/studies/{id}/runs`), and snapshot (`GET /v1/runs/{id}`) contracts are defined with `BudgetOverride`, `RunUsage`, `node_states`, `last_seq`, `ETag`, `Idempotency-Key`, and active-run conflict (`409 ACTIVE_RUN_EXISTS`) responses.
- [ ] Research Plan approval (`POST /v1/runs/{id}:approve` accepting `{ plan, plan_version }` where `plan` directly `$ref`s the `C-02` `ResearchPlan` schema), cancellation (`POST /v1/runs/{id}:cancel`), and terminal-only replay (`POST /v1/runs/{id}:replay` returning `409 INVALID_STATE` for active Runs) specify required `Idempotency-Key` and `If-Match` headers plus normal and error examples.
- [ ] Resumable SSE stream (`GET /v1/runs/{id}/events`) documents `Last-Event-ID`, `after_seq`, and `REPLAY`-only `speed` query parameters and directly `$ref`s the `C-02` `RunEvent` schema.
- [ ] Spectral lint passes with zero errors and TypeScript/MSW code generation succeeds cleanly after these additions.

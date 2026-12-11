# 04: Brief, Claim, Panel, and Interview contracts + full C-01 acceptance gate

**What to build:** Complete the remaining output, verification, and stretch endpoints—published Brief JSON and Markdown export, Claims with resolved Citations, selected Panel Members, aggregated Panel Stats and robustness verdicts, filterable Panel Responses, and P1 Interview/Turn endpoints—then run the full lint, codegen, and `C-02` contract validation suite to prepare `C-01` for reviewer approval.

**Blocked by:** 03: Run lifecycle, Research Plan approval, and SSE stream contracts

**Status:** resolved

- [x] Published Brief endpoints (`GET /v1/runs/{id}/brief` reusing `C-02` `BriefDraft` section/validation-plan structure with `claim_ids`, disclaimer, and attribution; `GET /v1/runs/{id}/brief.md` returning `text/markdown`) and Claim endpoints (`GET /v1/runs/{id}/claims` with pagination/filters and `GET /v1/claims/{id}` with resolved Citation targets) are specified with examples.
- [x] Panel endpoints (`GET /v1/runs/{id}/panel` reusing `C-02` `persona_card`, `GET /v1/runs/{id}/panel/stats` composing `C-02` `compute_stats_out` and `compute_robustness_out`, and `GET /v1/runs/{id}/panel/responses` filterable by `persona_id`, `scenario_id`, and `variant` reusing `C-02` `PanelResponse.answers`) are specified with examples.
- [x] P1 stretch Interview endpoints (`POST /v1/runs/{id}/personas/{pid}/interviews` enforcing published-run eligibility via `409 INVALID_STATE` and `POST /v1/interviews/{iid}/turns` returning `SYNTHETIC` turns and `429 RATE_LIMITED`) are documented as P1/stretch with examples.
- [x] Full verification passes: Spectral lint reports zero errors, TypeScript types and MSW mock generation succeed cleanly from the complete contract, and `C-02` fixture/schema validation passes without regressions, ready for Tayeb and Samprity's sign-off.

## Comments

- Implemented in `contracts/openapi.yaml` (`9d2869a`, merged via `a56e366` and refined after two-axis code review in `bed8adc` on branch `contracts/c-01-openapi`).
- Automated verification passed on `bed8adc`: Spectral lint (`0 errors, 1 warning` on `InternalError`), `openapi-typescript` + `tsc --noEmit` (`openapi-msw`/`openapi-fetch`), `@redocly/cli bundle`, `openapi-spec-validator`, and `contracts/validate.py` (`153 events in 4 streams, agent and tool fixtures valid`). Ready for Tayeb and Samprity's approval.

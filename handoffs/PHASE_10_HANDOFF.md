# Phase 10 handoff: QA and backend integration
Status: COMPLETE

## What was built (files and folders, one line each)

- `apps/web/src/api/adapters.contract.test.ts` runs the shared behavioral contract on MockAdapter, HttpAdapter with MSW, or HttpAdapter with a supplied staging URL.
- `apps/web/src/api/contract-msw.ts` generates wire handlers from all 29 registered operations and serializes fixtures as JSON, multipart inputs, Markdown, and SSE.
- `apps/web/package.json` and `package-lock.json` add the two contract-test commands and the MSW development dependency.
- `apps/web/scripts/qa-browser.py` checks focus, route accessibility, console errors, and overflow, and drives representative journeys using the keyboard.
- The shared shell, controls, graph views, and Study layout fix the keyboard and accessible-name defects identified in the audit.
- `docs-analysis/INTEGRATION.md` provides the configuration-only switch, 29-endpoint backend checklist, staging test commands, and assumptions to verify.
- `handoffs/screens/phase10/` contains the two adapter screenshots and the browser audit summary.

| Route | Screen | Docs-to-endpoint coverage |
| --- | --- | --- |
| `/` | Landing and sign-in entry | Public static content; Firebase session and E01 after sign-in. |
| `/about` | Method, claim types and limitations | Public static content; E27 is called from Persona for pack attribution. |
| `/studies` | Workspace Study ledger | E01–E03, E06, E11; E02 supplies search, filters, sort, cursor, and latest Run. |
| `/studies/new` | Create Study | E03 and E11. E07–E09 become available after persistence. |
| `/studies/:id/edit` | Edit Study and manage Sources | E04–E05, E07–E09, E11–E12. |
| `/studies/:id/plan/:runId` | Versioned plan review | E13–E15 and E17. Approval queues execution and rejection requests cancellation. |
| `/runs/:runId` | Workflow, timeline, budget, and roster | E13, E15–E18, E22. |
| `/runs/:runId/brief` | Verified decision brief and Markdown | E18–E19, E21, and E23. |
| `/runs/:runId/evidence` | Claim and Source ledger | E08, E20, and E21. E21 supplies hydrated citations; E10 is exercised by the contract test. |
| `/runs/:runId/personas/:personaId` | Synthetic identity and responses | E22–E24 and E27. E25–E26 are tested API operations with no product Interview UI. |
| `/_gallery`, unmatched paths | Development component gallery and unavailable state | Gallery uses seeded Run reads. An unmatched path uses the route fallback. |
| Service probes | Liveness and readiness | E28–E29 are public and covered by the contract test. |

## Key decisions and why

- Both local adapter variants run the same records and assertions. The HTTP variant additionally verifies serialization, status codes, auth headers, SSE cursor resume and operation coverage against the generated MSW handlers. A separate environment-only check asserts that the live factory makes a wire request and the mock factory stays local.
- The real-backend command requires a fresh bearer and an explicitly chosen owned PERSONAL test workspace. It checks ownership before writes and attempts cleanup of its own Runs and Studies even if an assertion fails.
- Reproduced the live disclosure defect on Landing. It now labels the static specimen as fictional while the runtime Prototype data label is scoped to mock mode. The browser comparison used distinct records through the configured live HTTP path with the same application source.
- Fixed label-in-name mismatches on the brand and language controls, named the actual tab list, and removed absent dialog description references. Reserved scroll space for focused Study fields, changed the mobile navigation panel to stay in flow, and made the decorative graphs inert while retaining their visible React Flow credit and ordered text alternatives.

## Assumptions added (also logged in ASSUMPTIONS.md)

- A-027 describes the disposable staging workspace and the uploaded-note citation used to exercise the full contract, including exact Source resolution and the optional Interview API.

## Deviations from GUIDELINE.md, docs or Figma (and why)

- There is no root `CLAUDE.md`. Followed `AGENTS.md`, `AGENTS.override.md`, and the Phase 1–9 handoffs. Used the Phase 1 verified Figma Make inventory and the guidelines it maps.
- V2 Futurist Ledger overrides the Make archive's warm palette and legacy type defaults. React Flow's diagram presentation has an accessible text equivalent. The browser audit fixed keyboard defects while preserving both representations.
- Make shows a cancel-plan navigation action, staged unsaved Sources, and live estimate edits. The implementation separates navigation from cancellation, attaches Sources after a persisted Study exists, and displays the server estimate. The contract has no draft-estimate or independent rejection RPC.
- The documented Publish Gate publishes after verification following Founder approval. The Brief is immutable. The product UI exposes Markdown; the contract does not define PDF export. Evidence uses exact cited Chunks, and Persona exposes stored responses without inventing an Interview transcript. See [conflicts and resolutions](../docs-analysis/CONFLICTS.md).

## Changes to earlier work

- Added test-only wire handlers and regression coverage. The client operation registry, production adapters, and OpenAPI artifact are unchanged.
- Corrected the Phase 7–9 shell, graph, form, and public-sample accessibility and disclosure defects. Used known Study language on stored Study headings and decision copy.

## How to run and verify (exact commands, routes, env vars)

- App and fixtures from the repo root. Run `npm --prefix apps/web ci`, then `$env:VITE_API_MODE='mock'; npm --prefix apps/web run dev -- --host 127.0.0.1`. Use `/studies?role=founder` to exercise writes and `/runs/run_DemoEN?role=judge` for read-only artifacts.
- Build and contracts. Run `npm --prefix apps/web run build`, `npm --prefix apps/web run lint`, `npm --prefix apps/web run typecheck`, `npm --prefix apps/web test`, `npm --prefix apps/web run test:contract`, `npm --prefix apps/web run contract:openapi -- --check`, and `python contracts/validate.py`.
- Backend unit tests from `services/core`. Run `$env:PYTHONDONTWRITEBYTECODE='1'; uv run --no-project --isolated --with-requirements bebshax/llm/requirements.txt --with-requirements ../../evals/requirements.txt python -m pytest -q -p no:cacheprovider`.
- Live frontend. Set `VITE_API_MODE=live`, `VITE_API_BASE_URL`, `VITE_FIREBASE_API_KEY`, `VITE_FIREBASE_AUTH_DOMAIN`, `VITE_FIREBASE_PROJECT_ID`, and `VITE_FIREBASE_APP_ID`. Restart or rebuild using the same sources. The exact [environment-only diff and switch steps](../docs-analysis/INTEGRATION.md#switch-adapters) are in the integration guide.
- Staging contract tests. From `apps/web`, set `BEBSHAX_CONTRACT_BASE_URL`, `BEBSHAX_CONTRACT_TOKEN`, and `BEBSHAX_CONTRACT_WORKSPACE_ID` and run `npm run test:contract:live`. Follow the [disposable test setup](../docs-analysis/INTEGRATION.md#contract-tests).
- Chromium audit. Install Python Playwright and its Chromium browser with `python -m pip install playwright` and `python -m playwright install chromium`. Install axe-core in a temporary directory with `npm --prefix "$env:TEMP/bebsha-qa" install axe-core`. With the mock dev server running, set `$env:BEBSHAX_QA_AXE="$env:TEMP/bebsha-qa/node_modules/axe-core/axe.min.js"` and run `python apps/web/scripts/qa-browser.py`. Optional variables are `BEBSHAX_QA_BASE` for a non-default port, `BEBSHAX_QA_CHROMIUM` for an existing executable, and `BEBSHAX_QA_REPORT` for the JSON output path.

## Known issues and open questions for the human

- Provide the deployed backend root, Firebase web configuration, Google provider/domain setup, and disposable Founder credentials. Decide how users obtain read-only Demo access and verify that role behavior with the deployed service.
- Confirm the assumptions for Study filters and optimistic concurrency, queued/terminal semantics, resumable SSE, budget/rate limits, Citation retention, and historical pack attribution. The integration guide maps these to endpoint IDs and assumption records.
- Decide the deployment scope for Interview, PDF export, draft estimates, and Source-wide text viewing. E25–E26 are included in the contract suite and must be enabled in the staging target for the full suite.
- The build reports a dependency directive advisory. The Python LangGraph crash/resume tests report five upstream coroutine warnings and pass their assertions. No deployed backend credentials or real Google sign-in credentials were available for verification.

## What the next phase must know (APIs, names, conventions, gotchas)

- [INTEGRATION.md](../docs-analysis/INTEGRATION.md) is the entry point for backend wiring. Keep the 29 operations aligned with the registered client contract and regenerated OpenAPI.
- Treat Firebase web config as public, and keep test bearer tokens out of client builds and commits. Refresh the staging token before the live contract suite, which uses a supplied token for the test duration.
- Use the correct cache and SSE scope after principal changes. Approval uses the reviewed `plan_version`; Run creation and transitions use idempotency. The UI uses the persisted snapshot to decide when the immutable Brief is available.

## Verification results (build/lint/typecheck/tests, screenshots path)

- Vite production build, lint, and typecheck passed. All 27 Vitest tests passed, including seven adapter checks. The live contract command also passed all three checks over HTTP against a local fixture. The OpenAPI drift check and the 153-event contract validator passed. All 256 backend unit tests passed with the documented LLM and eval dependencies.
- Chromium covered 72 route cases including all ten product routes, the gallery and fallback, both themes, 320 and 1200 CSS px, and Bangla at 320 px. The audited route states recorded zero axe violations, fully obscured or hidden focus targets, console errors, and positive horizontal overflow. The keyboard journeys covered navigation, draft guard, Source tabs, plan approval through publication, citation modal focus return, and Persona filtering. [Audit summary](screens/phase10/audit-summary.json)
- The audit sampled WCAG 2.2 AA reflow, keyboard operation, focus order and visibility, accessible names and states, and contrast. Axe requested manual contrast review on overlapped Study fields and clipped Evidence rows. The focused fields scrolled into view and the computed foreground/background pairs passed the targeted theme checks. The lowest sampled text contrast on a semantic tint was 4.62:1 in light and 5.80:1 in dark; sampled field edges reached at least 3.45:1 and 3.75:1. Screen-reader and browser coverage beyond this Chromium audit remains to be verified. [WCAG 2.2](https://www.w3.org/TR/WCAG22/)
- Mode comparison showed seeded mock data and the Prototype data label, and distinct HTTP fixture data with the label absent in live mode. The live browser exercised `/v1/me` and the workspace Study page on the configured origin. [Screenshots](screens/phase10/)

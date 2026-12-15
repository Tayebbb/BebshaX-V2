# Phase 7 handoff: Study routes
Status: COMPLETE

## What was built (files and folders, one line each)

- `apps/web/src/pages/studies.tsx` implements the Workspace ledger, server search and filters, sort, cursor pagination, row actions, and request states.
- `apps/web/src/pages/study-form.tsx` implements the create and edit forms, ordered Scenarios, field validation, navigation guard, version recovery, and Study-to-Run submission.
- `apps/web/src/pages/study-sources.tsx` manages URL and file Sources for saved Studies.
- `apps/web/src/pages/study-plan.tsx` implements the versioned review, text edits, budget estimate, React Flow sequence, approval, and rejection.
- `apps/web/src/pages/study-layout.tsx`, `study.css`, and `apps/web/src/study-messages.ts` provide the Futurist Ledger components, tokens, and English and Bangla copy.
- `apps/web/public/fonts/` adds self-hosted Geist and Instrument Serif italic with their Open Font Licenses.
- `handoffs/screens/phase7/` contains desktop and mobile browser captures of the four routes and their main states.

| Route | Component |
| --- | --- |
| `/studies` | `StudiesPage` → `WorkspaceStudies` → `StudyRow` |
| `/studies/new` | `StudyFormPage` → `StudyForm` |
| `/studies/:id/edit` | `StudyFormPage` → `EditStudy` → `StudyForm` and `StudySources` |
| `/studies/:id/plan/:runId` | `StudyPlanPage` → `StudyPlan` → `PlanReview`, `Budget`, and `PlanGraph` |

## Key decisions and why

- Cursor pages are accumulated through the API layer under the existing Workspace Study query prefix so Study and Run mutations refresh the ledger.
- Study writes use the saved `If-Match` version. Single-flight submission separates a successful save from Run creation, so retrying after a Run error uses the saved Study. The edit form preserves Scenario IDs and normalizes the form to the returned record after a successful save.
- Plan approval checks that the Run still awaits approval, accepts only the reviewed `plan_version`, and uses the existing idempotent action. Rejection confirms cancellation, then shows the cancellation request and terminal state from the API. Approval opens Run progress, which follows the existing snapshot and SSE integration through publication.
- Judge access uses the validated Workspace permissions. The Study form and plan are readable in Demo, write controls are absent, and out-of-scope resources use the same unavailable state as missing records.

## Assumptions added (also logged in ASSUMPTIONS.md)

- A-021 covers the three-record Study cursor page, signed-out Study redirect, and active-Run row actions.
- A-022 covers the initial language and age choices and the save-before-attachment workflow.
- A-023 covers rejection through cancellation and snapshot-based estimates during text edits.

## Deviations from GUIDELINE.md, docs or Figma (and why)

- The checkout has no root `CLAUDE.md`. Used the supplied handoff protocol and repository `AGENTS.md` and `AGENTS.override.md`. Reviewed the original Make export and its three relevant page modules using the archive verified in Phase 1.
- The list displays the latest Run and Study metadata returned by the summary. Scenario counts and labels appear in Study detail because the summary response omits Scenarios.
- The form attaches Sources after the first save, consistent with the Source endpoint's Study ID requirement. The Make prototype stages unsaved Sources.
- The review exposes editable hypothesis, question, alternate wording, evidence-query, and probe text. Panel size and facets, question type and options, sensitivity, and Run limits display snapshot values. The contract has no draft estimate endpoint. See the [conflict record](../docs-analysis/CONFLICTS.md).

## Changes to earlier work

- Replaced the Phase 4 inline Study ledger and provisional plan surface. Run progress, Brief, and Evidence keep their existing route entry points.
- Moved the app to React Router's data router to use its navigation blocker for dirty Study forms, including browser Back. A `beforeunload` guard covers document navigation.
- Added paginated Study and pending Source support to the existing Phase 3 hooks. Added an explicit error reset to the Phase 4 Run action helper for approval refresh.
- Applied V2 tokens to the Study shell and screens, made dark the first-visit default, and compacted shared shell controls below 400 px to fit the 320 px viewport.

## How to run and verify (exact commands, routes, env vars)

- From the repo root, run `npm --prefix apps/web ci`, then `$env:VITE_API_MODE='mock'; npm --prefix apps/web run dev -- --host 127.0.0.1`.
- Open the routes below at `http://127.0.0.1:5173`. Add `state=dark-en`, `dark-bn`, `light-en`, or `light-bn` to select the display mode on reload.
- Run `npm --prefix apps/web run typecheck`, `npm --prefix apps/web run lint`, `npm --prefix apps/web test`, `npm --prefix apps/web run build`, and `npm --prefix apps/web run contract:openapi -- --check`. Run `python contracts/validate.py` from the repo root.

| Mock state | Route, IDs, or action |
| --- | --- |
| Writable ledger and existing edit | `/studies?role=founder` in `ws_Personal`. Open `/studies/std_PersonalEN/edit`. Latest seeded Run is `run_PersonalEN`. |
| Pagination, sort, and filters | `/studies?role=judge` in `ws_Demo`. Load more appends the fourth Study to the first three. `std_DemoEN` matches English. `std_DemoPlanBN` matches Awaiting approval. Search for `xyz unmatched` to exercise loading then the no-match state. |
| Empty Workspace | In a disposable Founder tab, delete its only initial Study, `std_PersonalEN`, through the row confirmation. A fresh tab restores seed data. |
| Create and edit with validation | `/studies/new?role=founder`. Submit a blank form. Fill the required fields, add up to three distinct Scenarios, reorder, and save. Note the returned `std_…` ID. From the edit route, change a field, choose Back to Studies, and exercise both guard actions. |
| Source intake and removal | Open a saved Study and upload a nonempty TXT file. The mock progresses from Pending to Ready. `src_PersonalEN` and `src_DemoBN` are seeded alternatives. The mock URL and PDF ingestion paths show asynchronous failure as recorded in A-006. |
| Founder plan review, approve, reject | Create a plan for `std_PersonalEN` or a new Study. Use the returned `run_…` at `/studies/:id/plan/:runId`. Reject once, wait for Cancelled, then create a fresh Run to test approving through Published. |
| Read-only form and plan | `/studies/std_DemoBN/edit?role=judge` and `/studies/std_DemoPlanBN/plan/run_DemoPlanBN?role=judge`. Direct `/studies/new?role=judge` shows the permission state. |
| Budget and degraded Run | `/studies/std_DemoBudget/plan/run_DemoBudget?role=judge` shows the saved estimate above the five-call cap and the terminal state. |
| Visitor and mismatched resources | Add `role=visitor` to any Study route to verify the Landing redirect. A Judge opening `std_PersonalEN` receives the unavailable state. Use `/studies/std_DemoBN/plan/run_DemoPlanBN?role=judge` to verify that a valid Run under the wrong Study is unavailable. |
| Request and version errors | Use development query parameters `apiOperation=listStudies&apiError=NOT_FOUND`, `apiOperation=createStudy&apiError=POLICY_REFUSED`, `apiOperation=patchStudy&apiError=VERSION_CONFLICT`, `apiOperation=createRun&apiError=ACTIVE_RUN_EXISTS`, `apiOperation=getRun&apiError=NOT_FOUND`, or `apiOperation=approveRun&apiError=VERSION_CONFLICT`. Target the route or action that invokes the named operation. Remove the fault to retry. |

## Known issues and open questions for the human

- Phase 7 verification used mock mode. A deployed service and Firebase session were outside the verification environment.
- Vite reports a main-chunk size advisory and a compiler-runtime directive advisory. React Flow and its CSS are loaded with the plan route.

## What the next phase must know (APIs, names, conventions, gotchas)

- Use the existing `useRunProgress` hook for the snapshot and resumable SSE. Plan authoring and approval live in the Study route. Keep links from Run progress to `/studies/:id/plan/:runId` while a Run awaits approval.
- `useStudyPages` and `useListStudies` share the same Workspace invalidation prefix. `useListSources` accepts `pollPending: true` for pending ingestion. Components should continue to use API hooks only.
- The Study routes use the Phase 4 Prototype data indicator. Keep mode, degraded, and lifecycle status distinct. The graph represents workflow stages and makes no claims about research results.
- Keep both language keys in `study-messages.ts` for Study-specific UI. Source and Study records retain their own content language.

## Verification results (build/lint/typecheck/tests, screenshots path)

- Production build, lint, typecheck, OpenAPI drift check, all 20 existing Vitest tests, and the contract validator passed. The validator checked 153 events across four streams plus agent and tool fixtures.
- Chromium and Playwright mock checks passed for list loading, empty and error states, retry, pagination, sort and filters, Study create and edit persistence, one to three ordered Scenarios, validation, the navigation and reload guards, confirmed deletion, and TXT Source upload and removal.
- Browser checks passed for Run rejection through cancellation, edited-plan approval through publication, retry after Study-to-Run partial success, approval-version conflict recovery, Study write conflicts, Judge permission and identity mismatch paths, and Visitor redirects on all four routes.
- Captured 16 screenshots in [screens/phase7](screens/phase7/) at 320, 390, and 1440 CSS px. Checked narrow layouts for horizontal overflow and inspected English and Bangla captures in both themes. Primary action text contrast is 5.87:1 in light and 15.81:1 in dark.

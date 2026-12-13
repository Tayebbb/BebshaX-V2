# Phase 11 handoff: signature components and their rendered-content assertions
Status: COMPLETE

## What was built (files and folders, one line each)

- `apps/web/src/components/core/journey.tsx` holds the `JourneyTracker` (four stages, one row) and the `NextStepBar` (the single next action).
- `apps/web/src/components/core/journey-stages.ts` holds `journeyStages` and `journeyStageFor`, which maps a record status onto the stage the founder is on.
- `apps/web/src/components/core/wizard.tsx` holds `WizardShell` (one question per step, labelled step indicator, Back / Reset / Close / Continue) and `WizardDialog` (modal, full screen below 640px).
- `apps/web/src/components/decision-wizard.tsx` holds the four-step `DecisionWizard`: Business, Decision, Options, Plan, with option cards and a smart default pre-selected.
- `apps/web/src/components/decision-graph.tsx` holds the landing Decision graph: one decision branching into two options, converging on the sources, then the brief.
- `apps/web/src/components/landing-method.tsx` holds the landing "How it works" section, pairing the Decision graph with the four JourneyTracker steps.
- `apps/web/src/pages/run-layout.tsx` exports `RunJourney`, the tracker and next-step bar pair every Run surface shows.
- `apps/web/src/pages/run-overview.tsx`, `run-brief.tsx`, `run-evidence.tsx`, `run-persona.tsx` and `study-plan.tsx` render the journey pair.
- `apps/web/src/pages/studies.tsx` renders the tracker on every decision row and opens the New decision wizard as a modal.
- `apps/web/src/pages/study-form.tsx` renders the same wizard as the full-page `/studies/new` route and creates the Study on the last step.
- `apps/web/src/pages.tsx` renders the landing Decision graph through `LandingMethod`.
- `apps/web/scripts/qa-browser.py` asserts rendered content for every signature component, with several selectors per component.
- `apps/web/scripts/qa-graph.py` checks the landing Decision graph alongside the two app graphs.
- `apps/web/scripts/qa-shots.py` captures the Phase 11 screens for visual review.
- `apps/web/src/pages/study.css` styles the tracker, the next-step bar, the wizard and the Decision graph nodes.

| Route | Screen | Signature components asserted |
| --- | --- | --- |
| `/` | Landing and sign-in entry | Landing Decision graph (5 nodes, 5 edges) |
| `/about` | Method, claim types and limitations | None added |
| `/studies` | Workspace decision ledger | Journey tracker on each decision row |
| `/studies/new` | New decision wizard | Wizard shell and step indicator |
| `/studies/:id/edit` | Edit decision and manage sources | Unchanged |
| `/studies/:id/plan/:runId` | Versioned plan review | Decision graph, journey tracker, next-step bar |
| `/runs/:runId` | Workflow, timeline, budget and roster | Decision graph, journey tracker, next-step bar |
| `/runs/:runId/brief` | Verified decision brief and Markdown | Claim Stamps, journey tracker, next-step bar |
| `/runs/:runId/evidence` | Claim and source ledger | Claim Stamps, journey tracker, next-step bar |
| `/runs/:runId/personas/:personaId` | Synthetic identity and responses | Persona response tracker, journey tracker, next-step bar |

## Key decisions and why

- D-003: the New decision wizard owns the questions. `/studies/new` no longer renders a long form; it renders the same four-step `DecisionWizard` the modal opens, so the two entry points cannot drift. Answers persist to `localStorage` under `bebshax.decision-draft.v1`.
- D-004: every signature component exposes a stable hook class. `ClaimStamp` had no class of its own, so the Evidence assertion matched nothing and the check passed vacuously.
- The React Flow theme variables were scoped to `:is(.study-root, .run-root) .study-graph`, which the landing page is not inside. The landing Decision graph rendered five visible nodes with transparent backgrounds until the scope was widened. The node count was 5/5 and the component still looked broken.
- The Run overview had two mint primary actions, one in the page header and one in the next-step bar. The header copy was removed so the screen keeps one primary action.
- The NextStepBar is `position: sticky; bottom: 0` on the decision screens, so the next action stays reachable without scrolling back to the top.
- `journeyStages` and `journeyStageFor` moved into `journey-stages.ts` so `journey.tsx` exports only components and React Fast Refresh keeps working in development.
- The Decision graph on the landing page is decorative and `inert`, with an ordered text list of the same four steps beside it, matching the approach already used by the app graphs.

## Assumptions added (also logged in ASSUMPTIONS.md)

- None. No new backend facts were assumed.

## Deviations from GUIDELINE.md, docs or Figma (and why)

- The execution file requires the Decision graph in the landing "How it works" section. It is rendered as a React Flow graph with the same visual language as the app graphs, sized to fit the section rather than filling it.
- The impeccable detector reports `overused-font` for Geist and `italic-serif-display` for Instrument Serif on every screen. Both fonts are named by the execution file, so the finding is logged rather than acted on. The same applies to the `italic-serif-display` finding on `h1.study-heading`, which is the mandated single serif accent word.

## Changes to earlier work

- `/studies/new` changed from a single scrolling form to the four-step wizard. The edit route keeps its form and its unsaved-change guard.
- The "New study" action on `/studies` changed from a link to a button that opens the wizard modal.
- `ClaimStamp` gained a `claim-stamp` class. `pages.tsx` was extracted into `components/landing-method.tsx` for the method section.
- `apps/web/src/pages.tsx` was normalised from CRLF to LF line endings. Every editor write against the CRLF file failed with "The edit base changed before commit".

## How to run and verify (exact commands, routes, env vars)

- App and fixtures from the repo root. Run `npm --prefix apps/web ci`, then `$env:VITE_API_MODE='mock'; npm --prefix apps/web run dev -- --host 127.0.0.1`.
- Build and checks. Run `npm --prefix apps/web run build`, `npm --prefix apps/web run lint`, `npm --prefix apps/web run typecheck`, `npm --prefix apps/web test`, `npm --prefix apps/web run test:contract`, `npm --prefix apps/web run contract:openapi -- --check`, and `python contracts/validate.py`.
- Graph rendered-content check. Install Python Playwright and Chromium with `python -m pip install playwright` and `python -m playwright install chromium`. With the mock dev server running, run `python apps/web/scripts/qa-graph.py`. It covers the run graph, the plan graph and the landing Decision graph at 768, 1200 and 1440px.
- Browser audit. Install axe-core in a temporary directory with `npm --prefix "$env:TEMP/bebsha-qa" install axe-core`. Set `$env:BEBSHAX_QA_AXE="$env:TEMP/bebsha-qa/node_modules/axe-core/axe.min.js"` and run `python apps/web/scripts/qa-browser.py`. Optional variables are `BEBSHAX_QA_BASE`, `BEBSHAX_QA_CHROMIUM` and `BEBSHAX_QA_REPORT`.
- Screenshots. Run `python apps/web/scripts/qa-shots.py` to write the Phase 11 screens to `handoffs/screens/phase11`.

## Known issues and open questions for the human

- The wizard creates the Study on its last step and sends the founder to the edit route to approve the plan. Whether the last wizard step should approve the plan directly is a product decision.
- The decision kind and business stage are recorded in the Study context string rather than as structured fields, because the contract has no field for them.
- The landing Decision graph is decorative. If it is ever made interactive, it needs a text alternative that names every node.

## What the next phase must know (APIs, names, conventions, gotchas)

- Every React Flow node must declare `width` and `height`. React Flow only paints a node it can measure, and it hides the rest with `visibility:hidden`.
- The React Flow theme variables must cover every page that hosts a graph. A new graph outside `:is(.study-root, .run-root, .marketing-page)` renders unstyled.
- The rendered-content assertions list several selectors per component and every one must reach the expected count. A single selector would let a component pass on the strength of one marker.
- `AGENTS.md` records the rendered-content rule, the React Flow node rule, the theme-scope rule and the LF line-ending requirement.
- Files in this repository are stored with LF line endings. A CRLF file cannot be edited through the editor tools.

## Verification results (build/lint/typecheck/tests, screenshots path)

- Vite production build, lint (0 warnings, 0 errors) and typecheck passed. All 27 Vitest tests passed.
- The Chromium audit covered 72 route cases across both themes, 320 and 1200 CSS px, and Bangla at 320 px. Every case recorded zero axe violations, zero fully obscured or hidden focus targets, zero console errors, and no positive horizontal overflow. Every rendered-content assertion passed. The keyboard journeys covered navigation, the New decision wizard, the draft guard, Source tabs, plan approval through publication, citation modal focus return, and Persona filtering. [Audit summary](screens/phase10/audit-summary.json)
- The graph check reported 9 cases with 9 matching visible node counts: the run graph 7/7, the plan graph 4/4 and the landing Decision graph 5/5, each at 768, 1200 and 1440px. [Screenshots](screens/graph/)
- The impeccable detector reported no new anti-pattern on the studies, new-decision, run or brief routes. The findings it did report, `overused-font`, `italic-serif-display`, `side-tab`, `nested-cards` and `line-length`, are all pre-existing and name fonts and headings the execution file mandates.
- [Phase 11 screenshots](screens/phase11/)

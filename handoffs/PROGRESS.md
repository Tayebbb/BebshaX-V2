# Progress

Last updated: Phase 11 complete.

## Current stage

Stage 5 (polish and QA) is in progress. Phase 11 added the missing signature
components (JourneyTracker, NextStepBar, WizardShell, the landing Decision graph)
and gave each of them a rendered-content assertion.

## Done

- Phase 11: `JourneyTracker`, `NextStepBar`, `WizardShell` and `WizardDialog` built
  and wired into every decision screen.
- Phase 11: the four-step New decision wizard replaces the long form on
  `/studies/new` and also opens as a modal from the "New decision" button.
- Phase 11: the landing Decision graph added to the "How it works" section.
- Phase 11: `qa-browser.py` asserts rendered content for every signature component.
- Phase 11: `qa-graph.py` covers the landing Decision graph.
- Phase 11: stable hook classes on every signature component.
- Phase 11: fixed the React Flow theme scope that left the landing graph unstyled.
- Phase 11: fixed the duplicate primary action on the Run overview.
- Phases 1 to 10: foundation, guided flows, landing and About, app screens, QA and
  backend integration. See `PHASE_1_HANDOFF.md` through `PHASE_10_HANDOFF.md`.

## Next

- The final report in `BEBSHAX_2_EXECUTION.md` still needs `docs-analysis/USABILITY_TEST.md`:
  five first-time-user tasks (start the sample decision, find the brief, see why a
  claim is labelled Synthetic, switch to Bangla, start a new decision), each clicked
  through in Playwright with a click count, fixing anything over three clicks.
- The decision wizard currently creates the Study and sends the founder to the edit
  route. Whether the last step should approve the plan directly is an open product
  question for the human.

## Decisions

- D-001 and D-002 in `DECISIONS.md` cover the rendered-content rule and the React
  Flow node rule.
- D-003: the New decision wizard owns the questions; the modal and the full-page
  route run the same component and share one localStorage draft.
- D-004: every signature component exposes a stable hook class for the assertions.

## Gotchas

- Files are stored with LF line endings. A CRLF file cannot be edited through the
  editor tools: every write fails with "The edit base changed before commit".
- React Flow only paints a node it can measure. Every node needs an explicit width
  and height.
- The React Flow theme variables are scoped to
  `:is(.study-root, .run-root, .marketing-page) .study-graph` and `.decision-graph`.
  A graph outside those roots renders unstyled.
- The dev server may already be running on port 5173. Vite refuses a second instance
  for the same project unless `--bypass-lock` is passed.

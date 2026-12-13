# Progress

Last updated: Stage 5 complete.

## Current stage

Stage 5 (polish and QA) is complete. The gap audit in
`docs-analysis/GAP_AUDIT.md` recorded every requirement as Done, Partial or
Missing; every Partial and Missing item has since been closed and verified.

## Done

### Stage 2a: gap audit

- `docs-analysis/GAP_AUDIT.md` marks every SIMPLICITY RULE 1 to 10, every
  LANDING PAGE section 1 to 7, every THE APP bullet and every QUALITY BAR
  line as Done, Partial or Missing, each with one line of evidence.

### Stage 3: landing and About

- Seven landing sections rebuilt in `apps/web/src/pages.tsx`.
- Seven licensed Unsplash photographs under `apps/web/public/images`, each as
  an AVIF and a WebP pair, with attribution in `CREDITS.md`.
- `apps/web/src/components/graded-photo.tsx` renders them with explicit
  dimensions and bilingual scene-based alt text. No photograph carries a name,
  a quote or a metric.
- Marketing navigation reduced to four anchors plus the language toggle,
  Log in and one call to action.

### Stage 4: app screens

- `apps/web/src/components/app-nav.tsx` adds the desktop rail (Today,
  Decisions, How it works), the mobile bottom tab bar and the app-level
  New decision action.
- Today and Decisions are separate screens. Decisions shows search only above
  eight decisions.
- The seeded sample decision is reachable from the landing page, including for
  signed-out visitors.
- The vocabulary sweep replaced Study, Run, Plan, Scenario, Evidence, Persona
  and Brief with Decision, Analysis, Research plan, Option, Sources, Simulated
  customer and Decision brief in English and Bangla.

### Stage 5: polish and QA

- The decision brief carries a top recommendation card, margin Claim Stamps
  and a Recharts interval visualisation, with the reading column capped at
  720px.
- The analysis overview carries a plain-language four-stage stepper.
- The pinned NextStepBar carries one real action on the brief, sources and
  simulated customer surfaces, and rests flush on the viewport floor.
- The wizard's final step approves the research plan and lands on the analysis
  overview instead of routing to the edit form.
- Opaque backgrounds replaced the translucent panels, which removed all 135
  incomplete colour-contrast findings.
- Scroll padding keeps focused controls clear of the fixed bars, which
  removed all 36 keyboard focus findings.
- The decision search and filter row moved off Today and onto Decisions, where
  the specification puts it. Today shows the Continue card, at most three
  recent decisions, and a "See all decisions" link.
- The Decisions search threshold is measured on the unfiltered list, so a
  search term can no longer unmount the input while the user is typing.
- A container query drops the JourneyTracker to two columns when it renders
  inside a narrow card, which keeps every stage label on one line.

### Stage 6: final verification pass

- Every check below was re-run against the running application after the
  stage work, and four defects were found and fixed that the earlier passes
  had missed. The closure record is in `docs-analysis/GAP_AUDIT_CLOSURE.md`,
  section 9.
- The QA and usability scripts wrote their reports to a path relative to the
  working directory, so a run started inside `apps/web` wrote to
  `apps/web/docs-analysis/`. The paths now resolve against the repository
  root and the stray directory was removed.

### Verification

- `apps/web/scripts/qa-browser.py`: 156 audited cases, 0 findings, exit 0.
- `apps/web/scripts/probe-focus.py`: 0 focus issues at 320, 390, 768, 1200
  and 1440px.
- `apps/web/scripts/probe-bar-bottom.py`: the bar rests on the floor at every
  width and never moves while the page scrolls.
- `apps/web/scripts/probe-wizard.py`: both wizard entry points approve the
  plan and land on the analysis overview.
- `apps/web/scripts/probe-app-nav.py`: 12 of 12 checks, no old vocabulary.
- `apps/web/scripts/probe-brief.py`: 12 of 12 checks, including readable
  option names on the interval chart axis.
- `apps/web/scripts/probe-usability.py`: 10 runs, 0 failures, no task over
  three clicks, at 1440px and 390px.
- `apps/web/scripts/qa-shots-landing.py`: overflow reports 0 instead of nan at
  390, 768 and 1440px in dark and light, English and Bangla, 15 of 15
  combinations with 0 console errors and 0 broken images.
- `apps/web/scripts/check-i18n-keys.py`: 744 keys in each language, all
  defined, the tables agree.
- `npx tsc --noEmit -p tsconfig.app.json`: clean.

### Repository

- `.gitattributes` normalises text files to LF and marks binaries so their
  bytes are never rewritten.
- `BEBSHAX_2_EXECUTION.md` is committed so the simplicity rules live in the
  repository.

## Next

- `docs-analysis/USABILITY_TEST.md` records the five first-time-user tasks
  with their click counts. Done.
- Measure LCP on slow 4G and enforce a budget in CI. The quality bar asks for
  LCP under 2.5s and nothing in the repository proves it.
- Add a lint configuration and make lint green. The quality bar asks for it
  and no lint setup exists.
- Decide whether the optional ⌘K command palette is implemented or formally
  recorded as out of scope.
- Author `BEBSHAX_1_SETUP.md`, or record that the request was superseded by
  `BEBSHAX_2_EXECUTION.md`. The file does not exist anywhere in the
  repository or in Git history.
- `skills-lock.json` carries an unstaged change from unrelated tool-installed
  skill updates. It was left out of every commit on purpose.

## Decisions

- D-001 and D-002 in `DECISIONS.md` cover the rendered-content rule and the
  React Flow node rule.
- D-003: the New decision wizard owns the questions; the modal and the
  full-page route run the same component and share one localStorage draft.
- D-004: every signature component exposes a stable hook class for the
  assertions.
- D-005: the wizard approves the research plan itself. The founder never
  routes through the edit form to approve a plan the planner already wrote.
- D-006: the pinned next-step bar and the mobile tab bar use opaque
  backgrounds. A translucent bar over scrolling content cannot be resolved by
  an automated contrast check, so the bar is measured rather than judged by
  eye.

## Gotchas

- Files are stored with LF line endings. A CRLF file cannot be edited through
  the editor tools: every write fails with "The edit base changed before
  commit".
- React Flow only paints a node it can measure. Every node needs an explicit
  width and height.
- The React Flow theme variables are scoped to
  `:is(.study-root, .run-root, .marketing-page) .study-graph` and
  `.decision-graph`. A graph outside those roots renders unstyled.
- The dev server may already be running on port 5173. Vite refuses a second
  instance for the same project unless `--bypass-lock` is passed.
- A full-page screenshot does not trigger lazy loading. The screenshot script
  scrolls the page first, or every below-the-fold photograph captures as an
  empty tile.
- `innerWidth` is a window property. Reading it off `documentElement` gives
  `undefined`, and the subtraction yields `NaN`.
- `data-wizard-step` sits on the wizard shell itself, so a locator for it has
  to match the shell, not a descendant of the shell.

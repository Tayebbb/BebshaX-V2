# Decisions

Durable record of decisions that are not derivable from the code alone. Each entry
records what was decided, why, and what would change the decision.

## D-001 — Keep React Flow, give every node explicit dimensions

Date: Phase 11
Scope: `apps/web/src/pages/run-overview.tsx`, `apps/web/src/pages/study-plan.tsx`
Status: Accepted

### What was decided

Both Decision graphs stay on `@xyflow/react`. Every node now carries explicit
`width`/`height` plus `initialWidth`/`initialHeight`, nodes are memoised, each graph is
wrapped in `ReactFlowProvider`, and `fitView` runs again in `onInit`.

### Why

The graphs were in the DOM but painted nothing: every node carried inline
`visibility: hidden`, no edge paths were rendered, and the viewport transform stayed at
the identity `translate(0px, 0px) scale(1)`, so `fitView` never ran.

The root cause is in React Flow's own `nodeHasDimensions` helper. A node is only
considered measurable when `measured.width ?? width ?? initialWidth` (and the matching
height) is defined. The app supplied none of them, so no node was measurable, so React
Flow hid every node and skipped the fit pass.

The alternatives were considered and rejected in this order:

1. **Downgrade to 12.x.** Rejected. `@xyflow/react@13.1.0` is the current `latest` on
   npm; the newest 12.x is `12.12.1`. Its peer range is `react >=18`, which React
   19.3.1 satisfies. There was no newer stable 12.x to move to.
2. **Remove React Flow and hand-roll static SVG.** Rejected because explicit dimensions
   fixed it at the source with no behavioural change to the graph. This remains the
   fallback if a regression appears.
3. **Add `ReactFlowProvider`, import `style.css` once, memoise arrays.** Necessary but
   not sufficient on their own. Provider and memoisation alone left every node hidden.

`style.css` was imported by both page modules. It is left in place for now because both
are the only consumers, and the build emits one stylesheet. Move it to the app entry if
a third consumer appears.

### What would change the decision

If a future `@xyflow/react` release changes how `nodeHasDimensions` treats declared
dimensions, or if the graphs need to become interactive, revisit the SVG fallback.

## D-002 — Signature components need rendered-content assertions

Date: Phase 11
Scope: `apps/web/scripts/qa-browser.py`, `apps/web/scripts/qa-graph.py`, `AGENTS.md`
Status: Accepted

### What was decided

The QA audit now asserts visible marker counts for each signature component in
addition to axe, focus, console and overflow checks. The Decision graph has a dedicated
check at 768, 1200 and 1440px. The rule is recorded in `AGENTS.md`.

### Why

The Phase 10 audit reported 72 audited route cases with zero findings while both graphs
rendered as empty boxes. A component that paints nothing still produces no axe
violations, no focus problems and no overflow, so axe cannot establish that a
signature component rendered.

The assertion must count *visible* markers. React Flow keeps unmeasurable nodes in the
DOM and hides them with `visibility: hidden`, so a plain node count would have passed
against a blank graph.

### What would change the decision

The skip list is explicit: the Decision graph is `hidden sm:block` and falls back to an
ordered text list below the `sm` breakpoint, so 320px is recorded as a skip rather
than a lowered expectation.

## D-003 — The Next decision wizard owns the questions, not a long form

Date: Phase 11
Scope: `apps/web/src/components/decision-wizard.tsx`,
`apps/web/src/components/core/wizard.tsx`, `apps/web/src/pages/study-form.tsx`,
`apps/web/src/pages/studies.tsx`
Status: Accepted

### What was decided

`/studies/new` renders the same four-step `DecisionWizard` that the "New decision"
button opens as a modal. The wizard replaces the old long form on that route: Business,
Decision, Options, Plan. Answers persist to `localStorage` under
`bebshax.decision-draft.v1`, so closing the dialog never loses work.

The `WizardShell` component owns the frame: one question per step, a labelled step
indicator, option cards with a smart default pre-selected, Back, Reset, Close and a
mint-pill Continue. The caller owns the step index and the answer state.

### Why

The execution file requires every question to be a wizard in the Twin style and
forbids long forms. The old `/studies/new` route was a single scrolling form with all
fields visible at once, which broke that rule and put the founder in front of eight
inputs before they saw one question.

One component now serves both entry points, so the modal and the full-page route
cannot drift apart. The draft key means a founder who closes the dialog and comes back
still has their answers.

### What would change the decision

If the backend gains a first-class partial-draft endpoint, the localStorage key is
replaced by a server-side draft and the same component keeps its shape.

## D-004 — The signature components get stable hook classes

Date: Phase 11
Scope: `apps/web/src/components/core/claims.tsx`,
`apps/web/src/components/core/journey.tsx`,
`apps/web/src/components/core/journey-stages.ts`,
`apps/web/src/pages/study.css`
Status: Accepted

### What was decided

Every signature component now exposes a stable class the QA scripts can assert on:
`.claim-stamp` on the Claim Stamp, `.journey-tracker` and `.journey-tracker-step` on
the tracker, `.next-step-bar` on the next-step bar, `.wizard-shell` and
`.wizard-shell-step` on the wizard, `.decision-graph` and `.decision-flow-node` on the
landing Decision graph.

The non-component exports (`journeyStages`, `journeyStageFor`) moved into
`journey-stages.ts` so `journey.tsx` exports only components and React Fast Refresh
keeps working.

The landing Decision graph reuses the app's React Flow theme. The `--xy-*` variables
were scoped to `:is(.study-root, .run-root) .study-graph`, which the landing page is
not inside, so the graph rendered with transparent node backgrounds.

### Why

The rendered-content assertions need a selector that means one thing. `ClaimStamp`
had no class of its own, so the check had to guess at a descendant selector and
silently matched nothing on the Evidence route. A component that renders an empty
container still satisfies `main .something button`, so the check must be pinned to
the component itself.

The CSS scoping was a real defect, not a test artifact: the landing graph was in the
DOM with all five nodes visible, but with no background, no border and no theme
variables. Only looking at the screenshot caught it. The node count was 5/5 and the
component still looked broken.

### What would change the decision

If the marketing shell is ever split out of `index.css`, the React Flow theme
variables should move with it rather than living in `pages/study.css`.


## Phase 13 release hardening

- Keep the pinned action bar inside the centered content column at wide desktop widths so it leaves the sidebar's keyboard targets clear.
- Register Today and Decisions for every entry URL and use the resolved run component directly on document load. Subsequent navigation still loads other screens on demand.
- Include the native role picker in the first render and reserve a column for the run seed so incoming data does not move either control.
- Run the production route matrix and the throttled performance probe in sequence on GitHub Actions so the browser checks do not compete with the LCP measurement.
- The detector's italic headline advisory does not override the Instrument Serif accent required by GUIDELINE_V2.md and BEBSHAX_2_EXECUTION.md.

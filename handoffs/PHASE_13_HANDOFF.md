# Phase 13 handoff: Frontend release hardening
Status: COMPLETE

## What was built (files and folders, one line each)

- `apps/web/src/session/runtime.ts` limits speculative private requests to signed-in sessions and discards stale warm results.
- `apps/web/src/router.tsx` keeps Today and Decisions available from any entry URL and renders a preloaded run route directly.
- `apps/web/src/components/` renders the role picker without a loading-width change and restores keyboard focus on dialog close.
- `apps/web/src/pages/run-layout.tsx` and `study.css` stabilize the run seed and keep the pinned bar clear of the desktop sidebar.
- `apps/web/scripts/` audits five viewport widths, rechecks partially obscured contrast targets, records CLS, and emits one landing document.
- `.github/workflows/frontend.yml` runs the verification commands on GitHub Actions.

## Key decisions and why

- Recheck ambiguous contrast targets after scrolling them into the reading area. Fail the browser matrix if the recheck reports a violation or still needs review.
- Run the throttled performance probe after browser QA so the measurements do not compete with the matrix.
- Retain the landing headline treatment specified by GUIDELINE_V2.md.

## Assumptions added (also logged in ASSUMPTIONS.md)

None.

## Deviations from GUIDELINE.md, docs or Figma (and why)

No redesign or product copy change. Browser and performance checks use mock mode.

## Changes to earlier work

The earlier matrix stopped at 1440 px and reported axe incomplete results separately. It now tests through 1920 px and treats unresolved axe checks as failures. LCP timing reports now include initial-load CLS.

## How to run and verify (exact commands, routes, env vars)

Use the mock production setup and commands in [Phase 12](PHASE_12_HANDOFF.md#how-to-run-and-verify-exact-commands-routes-env-vars). Run `python apps/web/scripts/probe-usability.py` with `BEBSHAX_QA_BASE` set to the same URL. To keep the checked-in results intact, set `BEBSHAX_QA_USABILITY` to a temporary JSON path first.

## Known issues and open questions for the human

- Vite still emits the dependency directive warning in `react-compiler-runtime`. The production build succeeds.
- The visual detector flags existing landing-page typography and card treatments for review. The project requires the italic accent.
- The performance evidence covers mock cold loads. Field data and live-backend latency were outside this verification.

## What the next phase must know (APIs, names, conventions, gotchas)

- The shell uses an 11rem rail at 768–1279 px and a 13rem rail inside the centered 1200 px workspace at 1280 px and wider. The pinned bar must follow the same geometry.
- A speculative warm-up failure should leave query error rendering to the route. Do not add detached promise handlers without rejection handling.
- CLS is the maximum session-window score during the probe's initial-load observation window.

## Verification results (build/lint/typecheck/tests, screenshots path)

See [the release audit](../docs-analysis/GAP_AUDIT_CLOSURE.md#12-release-hardening). Brief captures at the supported width endpoints are in `handoffs/screens/phase13/`.

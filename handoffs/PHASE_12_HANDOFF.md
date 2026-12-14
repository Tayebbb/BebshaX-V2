# Phase 12 handoff: Frontend production performance
Status: COMPLETE

## What was built (files and folders, one line each)

- `apps/web/src/` splits route, adapter and Bangla loading and defers the Brief interval chart.
- `apps/web/public/` ships responsive photographs and compressed webfonts.
- `apps/web/scripts/` adds the production server, route preloads and browser probes.
- `docs-analysis/lcp-runs.json` records five cold samples per scored route.
- `docs-analysis/GAP_AUDIT_CLOSURE.md` and `handoffs/PROGRESS.md` record the verification and open items.

## Key decisions and why

- Register run routes up front so the landing page can open the sample Brief by client-side navigation. Load the route components on demand.
- Keep anchored Brief sections laid out so the claim reference geometry stays stable. The 44 px link targets do not need extra padding.

## Assumptions added (also logged in ASSUMPTIONS.md)

None added during verification.

## Deviations from GUIDELINE.md, docs or Figma (and why)

No visual direction change. Verification exercised the production build in mock mode.

## Changes to earlier work

- Split English and Bangla catalog delivery while retaining key parity.
- Updated the browser audit for the production routes and verified navigation to the sample Brief from Landing.

## How to run and verify (exact commands, routes, env vars)

From the repository root in PowerShell. Install the web dependencies and Playwright Chromium if needed.

```powershell
$env:VITE_API_MODE = 'mock'
npm --prefix apps/web run build
npm --prefix apps/web run lint -- src
npm --prefix apps/web test
python apps/web/scripts/serve-dist.py 4177
```

With the server running in a separate terminal:

```powershell
$env:BEBSHAX_QA_BASE = 'http://127.0.0.1:4177'
$env:BEBSHAX_QA_AXE = (Resolve-Path 'apps/web/node_modules/axe-core/axe.min.js').Path
$env:BEBSHAX_QA_REPORT = Join-Path $env:TEMP 'bebsha-browser.json'
$env:BEBSHAX_QA_LCP = Join-Path $env:TEMP 'bebsha-lcp.json'
python apps/web/scripts/check-i18n-keys.py
python apps/web/scripts/probe-bangla.py
python apps/web/scripts/qa-browser.py
python apps/web/scripts/probe-lcp.py
```

## Known issues and open questions for the human

- Oxlint reports the existing React ref warning in `components/core/feedback.tsx`.
- Axe contrast checks marked incomplete need manual review. CLS and CI performance enforcement remain open.
- `BEBSHAX_1_SETUP.md` is absent from the repository and Git history reachable through local refs.

## What the next phase must know (APIs, names, conventions, gotchas)

- The LCP probe uses compressed, route-specific HTML. A host serving only the SPA fallback needs its own performance verification.
- Run LCP separately from browser QA to avoid competing for host CPU. The probe measures cold-cache medians at 390 px.

## Verification results (build/lint/typecheck/tests, screenshots path)

- Production build and TypeScript passed. Oxlint exited successfully and all 40 tests passed.
- All 144 production browser cases and the keyboard flows passed. The Brief had zero axe violations at 390 px in all four theme and language combinations.
- Bangla rendered on five routes with zero page errors. Each returned HTTP 200.
- See [the audit results](../docs-analysis/GAP_AUDIT_CLOSURE.md#11-production-performance-follow-up) for LCP medians and the screenshot path.

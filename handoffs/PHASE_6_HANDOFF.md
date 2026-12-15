# Phase 6 handoff: Futurist Ledger visual direction
Status: PARTIAL

## What was built (files and folders, one line each)

- `design/GUIDELINE_V2.md` records the new visual direction, tokens, typography, component patterns, imagery, and motion.
- `design/GUIDELINE.md` links to the visual override.
- `AGENTS.override.md` establishes V2 precedence for the specified visual rules.
- `docs-analysis/CONFLICTS.md` records superseded rules and starting color pairs that need adjustment for text contrast.
- Commit `3e6c45f` records the Phase 6 marketing routes and captures under `handoffs/screens/phase6/`. Those captures predate the V2 implementation.

## Key decisions and why

- Keep the visual revision in a companion document so the existing product and interface requirements remain easy to find.
- Preserve supplied token values as starting points and apply the 4.5:1 text contrast requirement to rendered combinations.

## Assumptions added (also logged in ASSUMPTIONS.md)

- No product or technical assumptions were added.

## Deviations from GUIDELINE.md, docs or Figma (and why)

- V2 supersedes the specified visual sections by request. The checkout has no `design/refs` directory, so the new values are recorded as supplied starting values.

## Changes to earlier work

- Added visual precedence links and updated the local repository rules. The Phase 6 marketing route changes are recorded in their separate application commit.

## How to run and verify (exact commands, routes, env vars)

- From the repository root, run `git show --check HEAD`. The documentation has no runtime, routes, or environment variables.

## Known issues and open questions for the human

- Exact accent and surface sampling requires the V2 references. The light action colors and dark tertiary text need contrast verification on the actual UI.

## What the next phase must know (APIs, names, conventions, gotchas)

- V2 applies to visual implementation. Continue to use the original guideline for product, roles, content, verification, honesty, accessibility, and routes.
- Show mock lifecycle states through the API layer, preserve the prototype disclosure, and keep Claim Stamp provenance accessible.

## Verification results (build/lint/typecheck/tests, screenshots path)

- Checked local Markdown links, the diff, and contrast for selected starting values. The visual specification is complete. Phase 6 application work is outside this update.

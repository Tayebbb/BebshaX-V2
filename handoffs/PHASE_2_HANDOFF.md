# Phase 2 handoff: design foundation
Status: COMPLETE

## What was built (files and folders, one line each)
- `PRODUCT.md` records the product truth, positioning, principles and accessibility constraints.
- `apps/web/` is a Vite/React/TypeScript application with Tailwind, shadcn-style primitives, Router and the foundation dependencies.
- `apps/web/src/index.css` and `apps/web/tailwind.config.js` define Ledger CSS and Tailwind tokens for light/dark themes.
- `apps/web/public/fonts/` contains the self-hosted Newsreader, Inter, Noto Serif Bengali, Hind Siliguri and JetBrains Mono assets.
- `apps/web/src/i18n.ts` defines the typed English and Bangla key catalog.
- `apps/web/src/context.tsx`, `apps/web/src/contexts.ts` and `apps/web/src/hooks.ts` provide theme, language and role contexts.
- `apps/web/src/components/shell.tsx` provides the responsive marketing and app shells.
- `apps/web/src/components/ui.tsx` provides Ledger-restyled shadcn/Radix-style buttons, chips, switches and dropdown controls.
- `apps/web/src/pages.tsx` provides the landing, method and studies foundation routes.
- `handoffs/screens/phase2/` contains the 320/768/1200/1920px captures for both shells, light/dark, and EN/Bangla.

## Key decisions and why
- Ledger is the established visual world: paper surfaces, hairline rules, explicit provenance and ink-on-paper actions.
- Light/dark follows OS preference until an explicit choice is persisted in `localStorage`.
- The app shell uses familiar top navigation, sidebar navigation and breadcrumbs; the marketing shell uses a compact responsive header.
- Mock UI uses `Prototype data` everywhere and does not claim a live backend.
- The role switcher is a local context stub for Visitor, Founder and Judge until Phase 4 session logic replaces it.

## Assumptions added (also logged in ASSUMPTIONS.md)
- No new assumptions were added. Existing Phase 1 assumptions A-001 through A-004 remain unchanged.

## Deviations from GUIDELINE.md, docs or Figma (and why)
- No deviations from the guideline. Ledger values override Make discrepancies recorded in `docs-analysis/CONFLICTS.md`.
- The app is mock-first and uses no live API calls.
- The app shell uses restrained flat surfaces and 44px controls instead of decorative card scaffolds.

## Changes to earlier work
- No changes to earlier Phase 1 files or handoffs.

## How to run and verify (exact commands, routes, env vars)
- `cd apps/web`
- `npm run dev -- --host 127.0.0.1`
- Marketing: `/`
- Method: `/about`
- App shell: `/studies`
- Run shell: `/runs/demo-run`
- No environment variables are required.
- Verification: `npm run lint`, `npm run typecheck`, `npm run build`.

## Known issues and open questions for the human
- Firebase authentication and real workspace switching are not implemented; the role switcher is intentionally a context stub.
- The app is foundation-only: create/edit studies, run progress, evidence, personas and briefs need later phases.
- Resolve the exact public About data source and live provider/quota configuration in later backend work.

## What the next phase must know (APIs, names, conventions, gotchas)
- **Token names:** `--bg`, `--surface`, `--surface-2`, `--ink`, `--ink-2`, `--border`, `--evidence`, `--synthetic`, `--assumption`, `--alarm`.
- **Tailwind conventions:** use `bg-*`, `text-*`, `border-*` and `font-*` aliases from `tailwind.config.js`; ink-on-paper primary uses `bg-ink text-bg`.
- **Typography tokens:** `font-ui`, `font-display`, `font-bn-ui`, `font-bn-editorial`, `font-mono`; the fixed scale is 12/14/16/18/22/28/36/48.
- **Spacing/radii:** use the 4px base and radius names `rounded-6`, `rounded-10`, `rounded-full`.
- **Motion:** use `ledger` and the 150/250/400/700ms Tailwind durations; animate transform and opacity only.
- **i18n key naming:** use flat dot names such as `nav.product`, `action.newStudy`, `claim.synthetic`, and `prototype.label`. Add the key to `messages.en` and `messages.bn` together.
- **Role API:** `useRole()` returns `{ role, setRole }`; valid roles are `visitor`, `founder`, and `judge`. Persistent keys are `bebshax-theme`, `bebshax-language`, and `bebshax-role`.
- **Theme API:** `useTheme()` returns `{ theme, setTheme }`; valid themes are `light` and `dark`.
- **Language API:** `useI18n()` returns `{ language, setLanguage, t }`; valid languages are `en` and `bn`.
- Components must consume hooks and receive no mocks or API calls directly.

## Verification results (build/lint/typecheck/tests, screenshots path)
- `npm run lint`: passed.
- `npm run typecheck`: passed.
- `npm run build`: passed.
- Detector: 3 contextual Inter overused-font warnings were reported; Inter is pinned by `design/GUIDELINE.md`, while Newsreader, Noto Serif Bengali and Hind Siliguri provide the editorial/Bangla voices.
- Representative wide, narrow, light, dark, English and Bangla captures were inspected.
- Screenshots: `handoffs/screens/phase2/`

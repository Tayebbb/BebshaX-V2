# Phase 9 handoff: Ledger polish
Status: COMPLETE

## What was built (files and folders, one line each)

- `apps/web/src/pages.tsx` reorganizes Landing and About around their existing content and actions.
- `apps/web/src/pages/run-evidence.tsx`, `run-claims.tsx`, and the core Citation Viewer separate Evidence filters, claims, and sourced records.
- `apps/web/src/index.css`, `pages/study.css`, and `tailwind.config.js` apply the Futurist Ledger palette, type, motion, and interaction states to both shells.
- `apps/web/src/pages/route-skeleton.tsx`, `App.tsx`, and the shared feedback components reserve layout space during route, session, and data loading.
- `apps/web/src/components/shell.tsx`, `components/ui.tsx`, `context.tsx`, and `i18n.ts` refine navigation, accessible labels, and locale presentation.
- `handoffs/screens/phase9/` contains 160 product-route captures, 16 development-gallery captures, and one Founder plan capture.

## Key decisions and why

- Landing, About, and Evidence had the weakest baseline hierarchy. Landing and About still used the warm Phase 2 palette. Evidence made its filter controls, claim list, and selected record compete for attention.
- Kept the single mint action for the next available task. On the signed-out Landing page that task is reading the method. The signed-in Landing action enters the workspace. About uses the existing Product or Workspace destinations by session state. A published Brief emphasizes the existing Markdown download. Evidence emphasizes the first resolved citation. Judge plans and read-only Persona views use reading controls and avoid a simulated write action.
- Kept desktop marketing motion to a short route entry and two below-the-fold method lists. Mobile skips the route and scroll reveals. Reduced motion disables both and removes stagger delays. Application pages use immediate content and short control feedback.
- Added localized brand and language labels, mock Workspace display names, document title, and Bangla step numbering. Typed IDs, dataset identifiers, and authored or API-provided text retain their source values.

| Route | Critique against GUIDELINE.md and what changed |
| --- | --- |
| `/` | **Focused fix.** The generic boxed hero treated the example and product proposition as equal headings. The asymmetric hero now prioritizes the decision, keeps one clear action, and presents the worked Claim as a cited ledger specimen. |
| `/about` | **Focused fix.** The opening read like a wall of copy. The scope limit now sits beside the opening thesis, and the four-step method uses localized numbering and consistent rules. |
| `/studies` | Search and metadata scan clearly. The list skeleton now mirrors the row columns, and the empty state relies on the single New study action in the header. |
| `/studies/new` | The step-by-step form supports one next action at 320 px. Shared focus and stronger field borders make the active input and save choices distinguishable. |
| `/studies/:id/edit` | The populated form and existing summary provide a clear editing hierarchy. Replaced the thin loading bars with field-shaped placeholders and kept Save study secondary to Create plan. |
| `/studies/:id/plan/:runId` | The review panels, estimate, and approval sequence form a useful audit trail. Loading now reserves the same two-column structure at desktop. The Founder view has one primary approval action, and the seeded Judge capture is read-only. |
| `/runs/:runId` | The workflow and budget are the main signals while running, and the Brief link takes precedence after publication. Simplified duplicate navigation and lowered the visual weight of routine Judge read access. |
| `/runs/:runId/brief` | The 720 px document, margin stamps, and withheld section distinguish results from gaps. Gave the existing download one primary treatment and kept claim links secondary. |
| `/runs/:runId/evidence` | **Focused fix.** The filters now sit in a shared toolbar. The claim list, selected verification, and exact quote have distinct visual roles. Citation detail remains available beside the source excerpt. |
| `/runs/:runId/personas/:personaId` | Identity leads into field provenance and stored responses with disclosure and monospace IDs. Preserved its reading hierarchy and applied shared document loading, Bangla leading, and quieter read-only context. |

## Assumptions added (also logged in ASSUMPTIONS.md)

- None. This phase changed presentation and navigation emphasis using the existing roles, operations, and route destinations.

## Deviations from GUIDELINE.md, docs or Figma (and why)

- The repository has no root `CLAUDE.md`. Used the repository agent files, Phase 1–8 handoffs, the original guideline and V2 override, and the recorded Figma inventory.
- Applied the V2 palette and type across the public routes as well as Studies and Runs. Used higher-contrast field edges, focus colors, and light semantic colors on the rendered palette.
- This phase preserves the existing public method and citation example. The V2 landing graph and wizard were outside the requested polish scope.

## Changes to earlier work

- Merged the Phase 7–8 route-scoped palette into the shared stylesheet so public and protected routes use the same tokens.
- Kept the existing Claim Stamp, role access, form actions and application behavior. Public CTAs prioritize valid existing destinations for the current session. The API layer, adapters, and fixtures have no diff against Phase 8.

## How to run and verify (exact commands, routes, env vars)

- From the repository root run `npm --prefix apps/web ci`, then `$env:VITE_API_MODE='mock'; npm --prefix apps/web run dev -- --host 127.0.0.1`.
- Use `state=dark-en`, `dark-bn`, `light-en`, or `light-bn`; set the viewport to 320, 768, 1200, or 1920 CSS px. The screenshot folders use `<width>/<state>/<route>.png`.
- Landing and About use `role=visitor`. Studies, create, and `/studies/std_PersonalEN/edit` use `role=founder`. Review uses `/studies/std_DemoPlanBN/plan/run_DemoPlanBN?role=judge`. To inspect the Founder approval hierarchy, start a new plan from the Founder ledger.
- Run screens use `run_DemoEN` or `run_DemoBN` with `role=judge`. Evidence selects `clm_DemoEN1` or `clm_DemoBN1`, and both Persona routes use `per_Prototype01`. The development gallery is `/_gallery?role=founder`.
- Run `npm --prefix apps/web run build`, `npm --prefix apps/web run lint`, `npm --prefix apps/web run typecheck`, and `npm --prefix apps/web test`. Use `git diff --exit-code 1a87eaf HEAD -- apps/web/src/api` to verify the API boundary.

The visible-text grep checks below returned zero matches. Dates and counts use the presentation locale; editable native numeric fields and typed resource IDs retain their canonical input format.

```powershell
rg -n --pcre2 '>\s*[\p{L}][\p{L}\p{N} ,.!-]{2,}\s*</' apps/web/src -g '*.tsx' -g '!*.test.tsx'
rg -n --pcre2 '(aria-label|placeholder|title|alt)=\x22[\p{L}]' apps/web/src -g '*.tsx' -g '!*.test.tsx'
rg -n --pcre2 '(?:DateTimeFormat\(\)|NumberFormat\(\)|toLocaleString\(\)|\.padStart\()' apps/web/src/pages.tsx apps/web/src/pages apps/web/src/components -g '*.tsx'
```

## Known issues and open questions for the human

- Layout-shaped placeholders reduce movement. The sampled 1200 px async routes still had a maximum cumulative layout shift of 0.0098 as loaded content arrived.
- The build still emits the dependency advisory for the React compiler-runtime directive.
- This phase verified rendered token contrast and focus behavior in Chromium mock mode. Full accessibility conformance and deployed service checks belong to Phase 10.

## What the next phase must know (APIs, names, conventions, gotchas)

- Root theme tokens now cover both shells. State cues combine semantic colors with text or iconography. Accent-filled actions use the shared `study-primary` CSS class, including on Run and public routes.
- `RouteSkeleton` selects display geometry from the current route. `PageSkeleton` can reserve either the full page or just the reading area when the header is already visible.
- The screenshot matrix holds the same data state across each four-width theme pair. UI locale may differ from the underlying Study or Plan language. Run artifacts use the bilingual Demo fixtures.
- Check the signed-out and signed-in public actions separately. A Visitor's primary Landing action opens Method, while the signed-in action opens Studies.

## Verification results (build/lint/typecheck/tests, screenshots path)

- Build, lint, typecheck, and all 20 Vitest tests passed. The API-layer diff is empty.
- Verified all 176 matrix PNGs at their specified widths and the supplemental Founder approval capture. All 176 matrix cases passed route rendering, theme and locale checks, and horizontal overflow checks in Chromium. Captures are in [screens/phase9](screens/phase9/).
- Verified Geist and Instrument Serif on the English public heading, Noto Serif Bengali and Hind Siliguri in Bangla, Bangla step digits, an enabled Founder approval action, desktop route entry, staggered method reveal, visible keyboard focus, and reduced-motion and mobile exceptions.
- The lowest checked semantic text contrast on a 12% tint was 4.62:1 in light and 5.80:1 in dark. The lowest checked field edge was 3.45:1 in light and 3.75:1 in dark. The lowest checked action contrast, including hover, was 5.00:1 in light and 13.41:1 in dark. [W3C text contrast guidance](https://www.w3.org/WAI/WCAG22/Understanding/contrast-minimum.html) · [W3C controls and graphical objects contrast guidance](https://www.w3.org/WAI/WCAG22/Understanding/non-text-contrast.html)

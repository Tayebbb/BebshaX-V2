# BebshaX Figma inventory

## Source and scope

[Figma Make project](https://www.figma.com/make/AEpW3kkxro0dW6qhpBC3xB/ব্যবসা-Styleguide-তৈরি). Figma MCP `get_design_context` returned 45 source and image resource links for the Make file. The Codex connector exposed the manifest but could not open the Make resource links. The inventory combines the manifest, the user-supplied Figma Make **Download code** archive (`E:/others/code.zip`), and computed styles and visible controls from the embedded preview at 651 CSS px. The ZIP's `Guidelines.md` has the same SHA-256 as [GUIDELINE.md](GUIDELINE.md). The ZIP is reference material outside the repository.

The supplied link is a Make project. Its pages, frames and component states are web routes and rendered sections in the inventory below. Native Figma Design page/frame/component IDs and variable collections need a corresponding Design file. Figma documents that Make design-context reads return project resources, while native layer metadata, variables and node asset exports apply to Design files. [Make context](https://developers.figma.com/docs/figma-mcp-server/bringing-make-context-to-your-agent/) · [Tool support by file type](https://developers.figma.com/docs/figma-mcp-server/tools-and-prompts/)

## Pages and major frames

Reference filenames below are relative to the Make ZIP. Measurements combine the generated CSS and the 651 px preview. The route paths in the left column are canonical except the explicitly marked reference gallery.

| Route and source | Layout, spacing, color and type | Frame copy, components and states |
| --- | --- | --- |
| `/` · `LandingPage.tsx` | Bordered ledger paper, header and footer. Desktop hero uses a split grid with a claim ledger and a 72 px gap. Narrow preview uses the stacked composition, 72/20/60 px hero padding, 48 px Newsreader headline and 36 px section headings. Ledger samples use 20 px padding, 10 px radius and type accents. | “Know what to test before you spend on research.” Demo and sign-in entry, Evidence/Synthetic/Assumption strip, four-step Method, Limits, dataset disclosure, Google/Email link tabs and prototype success state. EN/Bangla switch, Appearance, About and mobile bottom CTA. |
| `/studies` · `StudiesPage.tsx` | Desktop ledger table and toolbar, mobile rows/cards. Paper background, rule separators, 720 px title block and 48 px desktop/36 px narrow title. Narrow vertical padding 28/48 px. | “Resume an active decision study or frame a new one.” Search, status and language filters, updated/title sort, cursor-like load more, counts, Scenario labels and last Run/mode chips. Row menu with latest Run, edit and delete confirmation. First/next-page loading, empty/no-match, retry/rate-limit and read-only states. Rows route to pending plan, latest Run or edit. |
| `/studies/new` · `StudyFormPage.tsx` | Form beside 260–320 px summary rail at desktop, 720 px reading/form column, 14 px narrow panels, 18 px summary padding and 10 px panel radius. Mobile accordion and sticky action region. | “Frame a concrete decision.” Decision and context, ordered Scenarios, target-market facets and keyword chips, locale and Sources. Source mode tabs, URL/file list, progress, validation, remove and cancel, Study summary and “Create plan.” |
| `/studies/:id/edit` · `StudyFormPage.tsx` | Shared form and summary grid with populated sections. | “Edit decision frame.” Add/remove/reorder Scenarios, edit facets and Sources, validation and stale-write controls, “Save and create plan.” Demo shows permission feedback and disables the save action. |
| `/studies/:id/plan/:runId` · `StudyPlanPage.tsx` | Accordion editor ≤720 px beside a 260–320 px estimate rail with 32–72 px desktop gap. 36 px narrow header, 14 px panels and 10 px radius. Mobile collapses the rail and reserves space for the approval bar. | “Control the study scope, panel and spend before any prototype run begins.” Hypotheses, Panel, Questions, Evidence queries, Interview probes, Sensitivity and Budget frames. Version and status, live estimate, reset, cancel, approval dialog, over-budget and stale/error states. The Courier route showed the same Meal-kit plan fixture. |
| `/runs/:runId` · `RunPage.tsx` | Desktop graph/timeline with a 300 px side rail and 16 px gap. Narrow graph/timeline tabs. Budget and Panel Progress cards use 18 px narrow padding, 17 px Newsreader headings and 10 px corners. | “Scripted prototype run · no real streaming.” Plan, Evidence, Personas, Panel, Stats, Critic and Brief graph nodes, per-node status, event node filter, calls/tokens meters and Scenario grid. Replay 1×/4× controls, cancel confirmation, reconnect and degraded banners, terminal views and published state. |
| `/runs/:runId/brief` · `BriefPage.tsx` | Section rail (160 px desktop) and document panels, 720 px reading content, margin Claim stamps, 10 px corners. Narrow Claim Filters use 14 px padding/gap. Narrow sections use 16 px side padding and 24 px titles. | “Decision brief” and “Robustness” tabs. Summary, Evidence, Panel, Robustness, Contradictions, Assumptions, Validation plan and Limitations. Type/support/robustness filters, citation drawer, chart/table, Markdown export and replay. Robustness has verdict counts, risk sort, finding cards, Variant comparison and Panel diversity. |
| `/runs/:runId/evidence` · `EvidencePage.tsx` | Bordered two-pane paper ledger on larger screens. Left list ≥260 px, right Source document ≤660 px with 22 px padding and 10 px radius. Narrow layout uses tabs/stacking. | “Verify claims against exact source spans.” Claims, Sources, Panel link, Claim type/support filters, Claim and Source rows, Source viewer with highlighted spans/offsets and synthetic statistic or withheld warning. The Make structure is a split ledger; the architecture additionally plans a graph. |
| `/runs/:runId/personas/:personaId` · `PersonaPage.tsx` | Identity, response history and interview surfaces with 10 px corners. Narrow tab navigation, 20 px identity card padding, 20 px section headings and 11/12 px interview bubble padding. | “Persona P-07” sample. Identity field provenance, Scenario and Variant response filters, canned Interview transcript/composer, simulation and regional proxy disclosure, drift warning, loading and read-only states. |
| `/about` · `App.tsx` | Placeholder frame in AppShell, 56 px vertical padding, 700 px title cap, 36 px title in the preview. | “Pre-research triage, not demand measurement.” View studies link and placeholder panel. A full methodology, limitations and attribution screen is required by the docs. |
| `/_styleguide` · `App.tsx`, Make-only | 1200 px cap and 16 px side inset, 72 px header, paired light/dark swatches and component galleries, sample Claim margin with popover, typography rows and footer. | “Evidence should read like a ledger.” Colour system, all four stamp examples, Typography, Interface states in EN/Bangla × light/dark and Run outcomes selector with scripted replay links. Styleguide metadata and sample numbers are internal reference copy. No product route is specified for the gallery. |

## Shared and route-local components

| Scope | Source and inventory |
| --- | --- |
| Shell and galleries | `App.tsx` — `AppShell`, desktop rail, brand lockup, breadcrumbs, theme/language/Workspace controls, user menu, mobile nav and account sheet, skip link and status announcement. `Styleguide`, `ThemePreview`, `ComponentGallery`, `VariantSet`, `RunOutcomeGallery`. |
| Ledger primitives | `LedgerUI.tsx` — base Badge, ClaimStamp, SupportChip, RobustnessBadge, ModeBadge, StatusPill, SimulationBadge, ProxyBanner, ErrorEnvelopeCard, Button (primary/secondary/ghost/destructive), EmptyState, Skeleton, ConfirmDialog and Toast. Claim, support, status and mode use icon/text with semantic colors. Focus and permission states have separate treatments. |
| Citation detail | `CitationDrawer.tsx` — side drawer/mobile sheet with Claim metadata, Source Chunk quote and offsets, synthetic response/stat provenance, and a failed-verification view. The screen-local Claim filters, selection and drawers reference mock provenance. |
| Robustness | `RobustnessView.tsx` — verdict filter, risk sort, FindingCard, VariantChart, VariantTable and DiversityPanel. Interval rows, variant and baseline states, table fallback and verdict explanations. |
| Terminal feedback | `RunTerminalCard.tsx` — cancelled and budget states and all six failure classes. State-specific reasons and actions, separate success display in RunPage. |
| Source intake | `SourceUploader.tsx` — URL/file tabs, file picker/drop zone, validation, progress, source state rows and removal. States include pending/ready/failed and read-only. File and URL constraints defer to contract when ported. |
| Studies and plan | `StudiesPage.tsx` — StudyRunState, RowMenu and StudySkeleton. `StudyFormPage.tsx` — decision/scenario/target/source sections, scenario and keyword controls, summary and action bar. `StudyPlanPage.tsx` — PlanSection, EditableItems, Estimate, question editor and ApproveBar. |
| Run and Brief | `RunPage.tsx` — RunNode, BudgetMeter, PanelGrid, EventTimeline and graph/mobile list. `BriefPage.tsx` — BriefSectionBlock, ClaimRow, ClaimFilters, ScenarioComparison and Contradiction. |
| Evidence and Persona | `EvidencePage.tsx` — EvidenceFilter and SourceViewer including highlighted text and offset marks. `PersonaPage.tsx` — IdentityCard, ResponseHistory, simulated transcript bubble and composer, Scenario/Variant filters and mobile tabs. |

## Tokens and discrepancies

CSS custom properties in `src/index.css` are the Make equivalents of design variables. All ten semantic values match the guideline in both modes, ignoring hex letter case. Both computed themes were sampled in the preview.

| CSS variable | Light, Make and guideline | Dark, Make and guideline |
| --- | --- | --- |
| `--bg` | `#F6F2EA` | `#14130F` |
| `--surface` | `#FBF9F4` | `#1C1B16` |
| `--surface-2` | `#EDE7DA` | `#26241E` |
| `--ink` | `#1B1A17` | `#F1ECE0` |
| `--ink-2` | `#4D4A43` | `#B9B2A2` |
| `--border` | `#D9D1C0` | `#3A372E` |
| `--evidence` | `#1F6B4F` | `#5FCB9A` |
| `--synthetic` | `#8F4A06` | `#E8A24B` |
| `--assumption` | `#4A5A78` | `#9FB1D6` |
| `--alarm` | `#B3261E` | `#FF8A80` |

| Dimension | Comparison and Phase 2 rule |
| --- | --- |
| Color application and elevation | Core semantic stamp tints are 12% and sampled Lucide icons use 1.5 px strokes. Make also uses 5–10%, 40% and other tints, soft-border mixes and shadows outside popovers. Use governed chip tokens, hairline elevation and popover-only shadows. |
| Type | All five named font families and tabular numerals appear in CSS. Make also uses a desktop hero up to 72 px and 8, 11, 17, 19, 20 and 24 px examples outside the scale. The Bangla hero adds 0.1 line-height, while sample Bangla body computed to 1.1 versus English 1.5 and section headings were unchanged. Apply the guideline scale and add the 0.1 to each relevant English baseline. |
| Spacing and grid | 4 px base and many 1200/720 px caps align. Measured 14/18/22 px component spacing and route-specific breakpoints (for example 700, 767, 850 and 980 px) depart from the 4 px rhythm and common 320/768/1200 grid. Use the shared grid and spacing rules. The observed 10 px cards align with the radius scale. |
| Motion | The easing matches and reduced-motion styles exist. Make explicitly transitions `background-color` on body and runs a 1200 ms skeleton pulse. Keep transform/opacity only and use the guideline timing for transitions. |
| Copy and provenance | The styleguide has hardcoded specimens and a “WCAG checked” chip without audit evidence. Landing uses an attributed sample quote and synthetic N/interval without a `Prototype data` banner. Evidence and Persona use “Prototype” alone. Do not carry over unverified sample copy or compliance claims. Use the catalog disclosure wherever fixtures appear. |
| Claim stamps | Four stamp samples exist in the standalone styleguide. Shared ClaimStamp variants cover the three persisted types. Implement the Alarm treatment as a provenance-linked display state. The Make brief has an UNSUPPORTED row under Robustness. Withhold unsupported claims from findings. |
| Role and status | The Make shell is prototype state. Demo Plan displays editable-style controls even when approval is disabled. Study rows use fixture IDs and can present a mode label as status context. Enforce Demo read-only and use the Run state, mode and degraded flag independently. |
| Route scope | `/_styleguide` is reference-only, `/about` has placeholder copy and the Make Evidence view omits the planned graph. The ten guideline routes are the product surface. |

## Exported assets

| Asset | Provenance and verification |
| --- | --- |
| [favicon.png](assets/favicon.png) | Original Make ZIP `public/favicon.png`, 96 × 96, 2,410 bytes, PNG signature verified. SHA-256 `E83DFB12D209C2DA1390E424398F81E745992339073F7E6EF38AE8B5AEA1B522` matches the archive entry. Keep the original PNG. |

The signed-in Make editor showed `favicon.png` under `public/`. A fresh **Download code** export matched every file in the original ZIP byte for byte. Both exports contain one image file and zero standalone SVGs. The logo is styled “BX” text, UI icons come from Lucide and graphs are rendered by components.

The MCP manifest also lists ten hashed PNG resource links that the connector could not open. Their contents are unverified. Neither archive includes them, and the source and rendered screens show no corresponding image references. Phase 2 can use the Make source and exported favicon. See [conflicts](../docs-analysis/CONFLICTS.md) for the porting decisions.

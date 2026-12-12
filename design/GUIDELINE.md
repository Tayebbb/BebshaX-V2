# BebshaX Product and Interface Guidelines

Apply [BebshaX GUIDELINE V2](GUIDELINE_V2.md) to the visual sections it supersedes. This document governs all other requirements.

## Product

**Name:** BebshaX (ব্যবসা)

BebshaX is a verifiable synthetic-research copilot for early-stage Bangladeshi founders. A founder frames a business decision with one to three scenarios; AI plans a study for the founder to approve, gathers cited evidence, queries synthetic personas, computes intervals, and publishes a decision brief in which every claim is typed and verified.

BebshaX is **pre-research triage**. It never measures real demand and must never imply that synthetic findings are observed market behavior.

## Roles

- **Visitor:** Can understand the product and its methodology.
- **Founder:** Can frame decisions, approve study plans, review evidence and synthetic results, and publish decision briefs.
- **Judge:** Has read-only access to the Demo workspace.

## Product stack

- React
- TypeScript
- Tailwind CSS
- shadcn/ui
- Recharts
- React Flow
- Router
- English/Bangla i18n catalog
- Shared mock data in `mocks/`

## Visual direction: Ledger

The interface is editorial and audit-like: paper surfaces, hairline rules, restrained reading columns, and explicit provenance. It should feel rigorous and composed rather than decorative.

Do not use gradients, decorative blobs, or glass effects.

### Signature pattern: Claim Stamp

Every claim has a typed icon-and-text label in its margin. This **CLAIM STAMP** identifies the claim as Evidence, Synthetic, Assumption, or Alarm and opens the corresponding citation or provenance record. Color may reinforce a claim type, but iconography and text must always communicate it independently.

## Color tokens

All colors are CSS custom properties. The application supports light and dark themes, defaults to the operating-system preference, and persists an explicit user choice.

| Token          | Light     | Dark      | Use                         |
| -------------- | --------- | --------- | --------------------------- |
| `--bg`         | `#F6F2EA` | `#14130F` | Page background             |
| `--surface`    | `#FBF9F4` | `#1C1B16` | Primary paper surface       |
| `--surface-2`  | `#EDE7DA` | `#26241E` | Secondary paper surface     |
| `--ink`        | `#1B1A17` | `#F1ECE0` | Primary text and marks      |
| `--ink-2`      | `#4D4A43` | `#B9B2A2` | Secondary text              |
| `--border`     | `#D9D1C0` | `#3A372E` | Hairline rules and borders  |
| `--evidence`   | `#1F6B4F` | `#5FCB9A` | Cited evidence              |
| `--synthetic`  | `#8F4A06` | `#E8A24B` | Synthetic findings          |
| `--assumption` | `#4A5A78` | `#9FB1D6` | Assumptions                 |
| `--alarm`      | `#B3261E` | `#FF8A80` | Warnings and invalid states |

- Primary buttons use ink on paper: `--ink` background with `--bg` text.
- Chips use 12% tints of their semantic color.
- Text contrast must be at least 4.5:1.
- Color is never the only signal.

## Typography

- **Display:** Newsreader
- **UI:** Inter
- **Bangla editorial:** Noto Serif Bengali
- **Bangla UI:** Hind Siliguri
- **IDs and seeds:** JetBrains Mono
- Bangla content receives an additional `0.1` line-height.
- Type scale: `12 / 14 / 16 / 18 / 22 / 28 / 36 / 48`
- Use tabular numerals for measurements, intervals, dates, and counts.

## Layout and spacing

- Base spacing unit: `4px`
- Responsive grid: 4 columns at 320px, 8 columns at 768px, 12 columns at 1200px
- Maximum content width: `1200px`
- Maximum reading-column width: `720px`
- Radius scale: `6px / 10px / 999px`
- Elevation is expressed with borders. Only popovers receive a shadow.

## Icons

- Use Lucide icons at `1.5px` stroke width.
- Do not use emoji as interface symbols.

## Motion

- Easing: `cubic-bezier(0.22, 1, 0.36, 1)`
- Interaction transitions: `150–250ms`
- Component transitions: `250–400ms`
- Large transitions: `400–700ms`
- Animate only `transform` and `opacity`.
- Honor `prefers-reduced-motion`.

## Content and verification rules

- Every published claim is assigned a visible type.
- Evidence claims link to citations.
- Synthetic claims disclose that they come from generated personas.
- Assumptions identify what was supplied or inferred rather than observed.
- Alarm claims explain a limitation, contradiction, or verification failure.
- Intervals are preferred over false precision.
- Product language must consistently describe the output as decision support, never demand measurement.

Make all supported navigation, forms, filters, tabs, menus and dialogs functional using consistent mock data. Never simulate unsupported functionality or claim real backend connectivity; label mock screens 'Prototype data'. Writing: sober, specific, no filler, no fake stats or testimonials; synthetic content always labelled.

## DESIGN RULES

- Premium, distinctive, specific to this product; clear hierarchy and one primary action per screen.
- Avoid purple-blue gradients, blobs, default glassmorphism, centered hero plus three cards, emoji icons, filler copy, fake stats or testimonials.
- Relevant loading, empty, error, success and permission states.
- Fluid from 320 to 1920px; rethink layouts for mobile.
- WCAG 2.2 AA, keyboard and visible focus, 44px touch targets, reduced motion.
- Silky, continuous flow: marketing sections blend into each other; app screens stay quick and predictable.
- Selective, gently staggered scroll reveals; layout-matched skeleton loaders; subtle hover, press and focus feedback; lighter motion on mobile.
- Essential content is immediately accessible; motion never blocks reading or clicking.
- No scroll hijacking or bounce. 150-250ms interactions, 250-400ms components, 400-700ms large transitions; cubic-bezier(0.22,1,0.36,1); animate transform and opacity.

## Routes

Placeholders until built:

- `/`
- `/studies`
- `/studies/new`
- `/studies/:id/edit`
- `/studies/:id/plan/:runId`
- `/runs/:runId`
- `/runs/:runId/brief`
- `/runs/:runId/evidence`
- `/runs/:runId/personas/:personaId`
- `/about`

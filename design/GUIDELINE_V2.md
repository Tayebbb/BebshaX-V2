# BebshaX GUIDELINE V2 (visual direction)

This revision supersedes the visual direction, color tokens, typography, layout radii, motion details, and visual bans in DESIGN RULES of [GUIDELINE.md](GUIDELINE.md). The original product, role, content, verification, honesty, routes, and other requirements continue to apply, including layout spacing, accessibility, and responsive behavior.

## Direction

**Futurist Ledger.** Dark-first, precise, and business-grade. Hairlines, monospaced IDs, and the Claim Stamp convey rigor. Depth, light, spacing, and motion give the interface the feel of a serious instrument.

## Theme and tokens

Dark is the hero theme and the default on first visit. Light remains fully supported and meets contrast requirements. Persist the user's explicit choice.

Use these values as starting points and sample the exact accent and surfaces from `/design/refs`.

| Token | Dark | Light |
| --- | --- | --- |
| `--bg` | `#0A0B0D` | `#F6F7F3` |
| `--surface` | `#111214` | `#FFFFFF` |
| `--surface-2` | `#17191C` | `#EEF0EA` |
| `--surface-3` | `#1E2024` | |
| `--border` | `rgba(255,255,255,.08)` | `rgba(10,11,13,.10)` |
| `--border-strong` | `rgba(255,255,255,.16)` | |
| `--ink` | `#F2F3EF` | `#0E100D` |
| `--ink-2` | `#A4A8A0` | `#4A4F47` |
| `--ink-3` | `#6F746C` | |
| `--accent` | `#A6FFB4` (wizard screenshot mint) | `#0F8A4A` |
| `--accent-ink` | `#06140A` | `#FFFFFF` |

Reserve the accent for actions. Claim colors reinforce icon and text labels. Cyan distinguishes Evidence from the mint action color.

| Claim Stamp | Dark starting value |
| --- | --- |
| Evidence | Cyan `#5CC8E0` |
| Synthetic | Amber `#E8A24B` |
| Assumption | Periwinkle `#9FB1D6` |
| Alarm | Coral `#FF8A80` |

Derive light-theme Claim Stamp variants and verify at least 4.5:1 text contrast against the rendered surfaces in both themes. Adjust starting values as needed for text contrast, including text on primary actions.

## Surfaces and shape

- Layer surfaces with 1px hairlines and an inner top highlight on cards. Allow one faint accent radial glow at up to 12% opacity behind the hero and key cards. Subtle noise or grid texture is allowed.
- Avoid purple-blue or rainbow gradients, mesh blobs, blurred glass panels over content, heavy drop shadows, and pervasive neon.
- Use radii of 8px, 14px, 24px, and pill. Use an accent-filled pill with accent-ink text and a trailing chevron for primary buttons. Use ghost styling and a hairline border for secondary buttons. Inputs are 48px tall.

## Typography

- Use Geist for Latin UI and display. Use Instrument Serif italic for one to three emphasized words in a headline. Use JetBrains Mono for IDs and other monospaced content.
- Use Hind Siliguri for Bangla UI. Use upright type for Bangla and emphasize with Noto Serif Bengali weight or accent color. Keep the additional 0.1 line-height for Bangla.
- Use tabular numerals for data. Type scale in pixels is 12 / 14 / 16 / 18 / 22 / 28 / 36 / 48 / 64 / 80.

## Signature elements

- **Claim Stamp.** Restyle with V2 tokens and retain the type icon, label, and provenance link.
- **Wizard card.** Use the “01 / YOUR BUSINESS” eyebrow, a labeled four-step segmented progress indicator, a large headline, and a single-line helper. Option cards carry an icon, title, and caption. Selected options use an accent outline and tinted fill. Provide a pill Continue action and icon buttons for Back, Reset, and Close. Localize interface copy through the English and Bangla catalog.
- **Decision graph.** Use React Flow to show scenario → evidence → personas → brief on the landing and Run overview screens.

## Imagery

Use photography licensed through Unsplash or Pexels, with a consistent dark duotone or overlay. Subjects include South Asian small-business owners, shops, workshops, laptops with notebooks, taka notes, price tags, and planning on paper.

Use photos for atmosphere only. Keep them separate from names, quotes, ratings, logos, and numbers. Avoid implying a customer relationship or endorsement, and portray real people respectfully. Self-host optimized AVIF or WebP with explicit width and height. Lazy-load images below the fold. Record photographer, source URL, license, and date in `/public/images/CREDITS.md`.

## Motion

Use `cubic-bezier(0.22, 1, 0.36, 1)`. Wizard steps slide and fade using transform and opacity. Use one lightweight ambient hero animation, paused offscreen and under reduced motion. Include a scroll progress hairline in the navigation. Use counters only for true static product facts. Keep motion lighter on mobile.

## Honesty in UI theatre

Tie any building or analyzing screen to actual Run states from the API layer. In mock mode, reflect the mock lifecycle and show **Prototype data**. Do not present timers as work or use fabricated logos, statistics, testimonials, or “trusted by” claims.

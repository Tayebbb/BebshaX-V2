## 8. Closure (added after Stages 3, 4 and 5)

Every Partial and Missing item above was closed. The status column is left as
written at the audit point so the gap stays legible; this section records what
changed and where the fix lives.

### SIMPLICITY RULES

| # | Was | Now | Evidence |
|---|---|---|---|
| 1 | Missing | Done | `apps/web/src/components/shell.tsx` — the marketing nav carries four anchors plus the language toggle, Log in and one pill CTA. |
| 2 | Missing | Done | `apps/web/src/components/app-nav.tsx` — the desktop rail is exactly Today, Decisions, How it works, plus the New decision action; the mobile bottom tab bar carries the same three with a raised centre button. Asserted by `scripts/probe-app-nav.py`, 12 of 12 checks. |
| 3 | Partial | Done | One primary action per screen. The pinned bar carries the one next action; `scripts/qa-browser.py` asserts no screen exceeds it. |
| 4 | Partial | Done | `StudyHeader` and `RunTitle` carry title and one plain sentence; the landing and About pages open with their own heading and sentence. |
| 5 | Partial | Done | `RunJourney` renders the JourneyTracker and the pinned NextStepBar on every decision surface. The bar is `position: fixed` with an opaque background, so it rests on the viewport floor on a short page and stays there while a tall page scrolls. `scripts/probe-bar-bottom.py` confirms this at 320, 390, 768 and 1440px. |
| 6 | Done | Done | Unchanged. The wizard still runs as a modal and at `/studies/new`, and both now finish the same way. |
| 7 | Missing | Done | The landing hero's "Try a sample decision" opens the seeded sample's brief. A signed-out visitor reaches it in one click. `scripts/probe-usability.py` measures it. |
| 8 | Partial | Done | Empty, loading and error states each carry one sentence and one action. |
| 9 | Missing | Done | The vocabulary sweep replaced every old word in both languages. `scripts/check-i18n-keys.py` reports 743 keys per language and `scripts/probe-app-nav.py` reports no old vocabulary in the rendered pages. |
| 10 | Partial | Done | The edit route remains for editing an existing decision, but the create path is the wizard, and the brief discloses method behind `<details>`. |

### LANDING PAGE

| # | Was | Now | Evidence |
|---|---|---|---|
| 1 | Partial | Done | `apps/web/src/pages.tsx` — the hero carries the serif-italic headline, one sentence, the pill CTA "Try a sample decision", the ghost "See how it works", the product preview labelled "Prototype data", and a graded business photograph. |
| 2 | Missing | Done | The problem section carries one strong sentence and three short beats. |
| 3 | Done | Done | Unchanged. |
| 4 | Partial | Done | The interactive Claim Stamp demo is on the landing page; the "Honest limits" block is beside it. |
| 5 | Missing | Done | The "What you get" bento holds real components, at most six tiles. |
| 6 | Missing | Done | Four photo cards, each linking to the sample decision. |
| 7 | Partial | Done | The FAQ section carries six questions, a final CTA and the footer. |

**Photos and CREDITS.md**

| Item | Was | Now | Evidence |
|---|---|---|---|
| Licensed business images | Missing | Done | Seven photographs under `apps/web/public/images`, each as an AVIF and a WebP pair. `apps/web/public/images/CREDITS.md` records the photographer, source and licence for each. |
| Optimised AVIF/WebP, ≤200KB each | Missing | Done | The largest pair is the market stall at 105KB AVIF and 121KB WebP. |
| CSS grading and alt text | Missing | Done | `apps/web/src/components/graded-photo.tsx` applies the grade in CSS and carries bilingual scene-based alt text. |
| CREDITS.md | Missing | Done | `apps/web/public/images/CREDITS.md`. |

### THE APP

| Requirement | Was | Now | Evidence |
|---|---|---|---|
| Routes kept | Done | Done | Unchanged. All eight routes remain. |
| Nav shows Today, Decisions, How it works | Missing | Done | `apps/web/src/components/app-nav.tsx`. The route ID and the seed moved out of the visible heading copy. |
| Today | Partial | Done | The empty state offers "Start your first decision" and "Try a sample"; otherwise a Continue card for the latest decision with its JourneyTracker, and at most three recent decisions. The decision search and filter row was removed from Today: it belongs to Decisions, and Today carried it by mistake. A "See all decisions" link now points at the full list. |
| Decisions | Partial | Done | `apps/web/src/pages/decisions.tsx` — simple cards with a status chip. Search appears only above eight decisions, measured from the unfiltered list so that typing a term cannot unmount the input mid-search. |
| New decision wizard | Partial | Done | The four steps are Business, Decision, Options, Research plan. The modal and the full-page route run the same component and share one localStorage draft. The final step approves the research plan and lands on the analysis overview. `scripts/probe-wizard.py` confirms both entry points. |
| Plan approval | Partial | Done | The button reads "Approve and run the analysis". |
| Analysis | Partial | Done | `apps/web/src/pages/run-overview.tsx` — the four plain stages and the sentence "You can leave this page". |
| Decision brief | Partial | Done | The reading column is capped at 720px, the recommendation card sits at the top, the Claim Stamps sit in the margin, the Recharts interval chart is wired in, and the method stays behind "Details". `scripts/probe-brief.py` measures the column at 670px and the stamp edge at 489 against a prose edge at 653. |
| Sources and Simulated customer | Done | Done | Unchanged. Each pinned bar now carries its one next action. |
| Roles | Done | Done | Unchanged. |
| ⌘K palette | Missing | Deliberate omission | It is optional in the specification, and the app navigation is small enough that a palette would add a second way to reach three links. |

### Old-vocabulary grep

**No.** The button that read "New study" now reads "New decision". Every old
word in the inventory table above was replaced in English and in Bangla.
`scripts/check-i18n-keys.py` reports 743 keys per language with the tables in
agreement, and `scripts/probe-app-nav.py` reports no old vocabulary in any
rendered page.

### QUALITY BAR

| Requirement | Was | Now | Evidence |
|---|---|---|---|
| WCAG 2.2 AA | Partial | Rechecked in §11 | The production browser matrix found zero automated violations. Axe flagged some contrast checks for manual review. |
| Full keyboard use with visible focus | Partial | Done | `scripts/probe-focus.py` reports 0 focus issues at 320, 768 and 1200px across seven surfaces. The mobile tab bar is in the flow. The earlier 36 findings were fixed by scroll padding that keeps a focused control clear of the fixed bars. |
| Works from 320px to 1920px | Partial | Done | Overflow is 0 at every audited width. `scripts/probe-focus.py` and `scripts/qa-browser.py` cover 320, 390, 768, 1200 and 1440px. |
| LCP under 2.5s, no layout shift | Missing | Measured in §11 | See §12 for the browser matrix, slow-4G LCP and CLS results, and CI. |
| Routes code-split | Partial | Done | The decision surfaces are lazy-loaded. |
| English and Bangla complete | Partial | Done | The i18n key check confirms every key used in code is defined in both languages and the tables agree. |
| Build, lint, typecheck and tests green | Partial | Passed in §11 | The production build includes TypeScript checking. Oxlint exited successfully with one existing warning. |

### Explicit check results

| Check | Audit result | Now |
|---|---|---|
| Landing nav ≤4 anchors + language toggle + Log in + one CTA | Fail | Pass |
| App nav = Today, Decisions, How it works + "New decision" + mobile bottom tab bar | Fail | Pass |
| No old vocabulary visible in EN or Bangla | Fail | Pass |
| Sample decision reachable within 2 clicks from the landing page | Fail | Pass — one click |
| Brief reading column ≤720px with margin Claim Stamps | Partial | Pass — 670px column, stamps in the margin |
| Every landing quote labelled Synthetic or Prototype data; nothing testimonial-like | Partial | Pass — the quote block carries its own "Prototype data" label, and no testimonial, logo wall, rating or usage statistic exists on the landing page |

---

## 9. Final verification pass

The audit closure was re-checked against the running application after the
stage work, and four defects surfaced that the earlier passes had missed.

| Defect | Where | Cause | Fix | Evidence |
|---|---|---|---|---|
| Today carried the decision search and filter row | `apps/web/src/pages/studies.tsx` | The filter row was built into the shared list component and rendered on both screens | The row now renders only on Decisions; Today keeps the Continue card, the recent list and a "See all decisions" link | `scripts/qa-browser.py`, 156 cases, 0 findings |
| The Decisions search input could vanish mid-typing | `apps/web/src/pages/decisions.tsx` | The "more than eight decisions" threshold was measured on the filtered result set, so a term that matched few decisions unmounted the input | The threshold now comes from a separate unfiltered count query | `scripts/qa-browser.py` keyboard flow |
| Journey tracker labels wrapped to three lines inside cards | `apps/web/src/pages/study.css` | A four-column grid was sized for the page width, not for the narrower card that also renders the tracker | A container query drops the tracker to two columns when its own container is under 560px | Measured label height 16px in a 331px card |
| QA and usability scripts wrote reports to the wrong path | `apps/web/scripts/*.py` | Output paths were relative, so a run started in `apps/web` wrote to `apps/web/docs-analysis/` | Paths now resolve against the repository root | `docs-analysis/usability-runs.json` written at the repository root |

Final verification, all re-run against the application after these fixes:

| Check | Result |
|---|---|
| `npx tsc --noEmit -p tsconfig.app.json` | Exit 0 |
| `scripts/check-i18n-keys.py` | EN = 744, BN = 744, every key defined, tables agree |
| `scripts/qa-browser.py` | 156 audited cases, 0 with findings, exit 0 |
| `scripts/probe-app-nav.py` | 12 of 12 checks |
| `scripts/probe-brief.py` | 12 of 12 checks, including option names on the interval chart axis |
| `scripts/probe-wizard.py` | Modal and full-page both land on the analysis overview |
| `scripts/probe-focus.py` | 0 focus issues |
| `scripts/probe-bar-bottom.py` | 0 failures, `floorGap = 0` at every width |
| `scripts/probe-usability.py` | 10 runs, 0 failures, 0 tasks over three clicks |
| `scripts/qa-shots-landing.py` | 15 of 15 combinations, overflow 0, console errors 0, broken images 0 |

---

## 10. What was deliberately left out

- **The ⌘K command palette.** Optional in the specification. The app navigation
  holds three destinations and one action, so a palette would be a second route
  to the same four places.
- **LCP and lint before the performance follow-up.** The current measurements and lint results are in §11.

## 11. Production performance follow-up

The Brief retains 44 px claim links and keeps its anchored sections laid out.
The wider horizontal gap alone failed axe at 390 px. Axe identified an overlap
with an evidence link inside a deferred section. Keeping the anchored sections
laid out resolved the failure in both themes and languages.

- Production build and TypeScript passed. The entry chunk was 290.77 kB
  uncompressed and 89.82 kB gzipped. Vitest passed all 40 tests.
- Oxlint exited successfully with the existing React ref warning in
  `components/core/feedback.tsx`. Vite emitted a dependency directive warning.
- The production browser matrix passed 144 cases across 390, 768 and 1440 px
  in both themes and languages. Keyboard flows passed, including opening the
  sample Brief from the landing page. Axe reported no violations and flagged
  contrast checks for manual review in 26 cases.
- The i18n checker found 710 keys per language. Landing, About, Today,
  Decisions and the sample Brief rendered in Bangla with no page errors and
  returned HTTP 200.


### Mobile LCP

Both runs used compressed production assets, a 390 × 844 Chromium viewport,
slow 4G, 4× CPU throttle and five cold navigations per route after a discarded
warm-up. Host CPU in the five seconds before each run was 0–4% and 9–18%,
respectively. Every route median was under the 2,500 ms budget. The Brief had
one repeat-run sample at 2,516 ms. [Current raw samples](lcp-runs.json)

| Route | Run 1 median (ms) | Run 2 median (ms) |
|---|---:|---:|
| Landing | 2,348 | 2,316 |
| About | 2,236 | 2,208 |
| Today | 2,152 | 2,164 |
| Brief | 2,364 | 2,368 |


### Rendered checks

The mobile screenshots show the focused claim reference in
[light English](../handoffs/screens/phase12/brief-claims-390-light-en.png)
and [dark Bangla](../handoffs/screens/phase12/brief-claims-390-dark-bn.png).
The usability probe passed all ten tasks, with the sample Brief opening in
one click at 390 and 1440 px. [Usability report](usability-runs.json)


## 12. Release hardening

- Expanded Chromium coverage to 320, 390, 768, 1440 and 1920 px in both
  themes and languages. The first 1920 px run found 18 focus failures from
  the pinned next-step bar covering the sidebar's New decision link. The
  bar now follows the centered content column at that width.
- Rechecked contrast findings in the visible reading area. The browser audit
  now reports any remaining incomplete checks and fails when they need review.
- Tested a direct visit to a protected Brief with a fresh signed-out session.
  The session guard handles the visit without prefetch errors. Failed
  speculative requests leave error handling to the mounted screen, and warm
  results from an old session cannot populate the current cache.
- Removed the role picker's changing-width fallback and reserved a column for
  the Brief's analysis seed. The performance probe records the largest
  layout-shift session during each cold-load observation window.
- Kept focus restoration on the dialog opener while removing the React ref
  lint warning. The keyboard test verifies focus after dismissing both a
  claim dialog and a citation dialog.
- Registered Today and Decisions for navigation from the sample Brief. The initially resolved run route now renders directly without a second lazy resolution.
- Added GitHub Actions checks for the production build, unit tests, lint,
  translations, usability, accessibility and LCP.


### Final results

Build, TypeScript, lint and all 40 unit/integration tests passed. All 240
browser cases and the keyboard flows passed, with zero axe violations and
zero incomplete checks after contrast rechecks. Bangla had 710 keys matching
English and rendered without page errors on all five sampled routes. The
usability probe passed all ten tasks. The pinned bar aligned with the sidebar
at 1200, 1210, 1279, 1280, 1440 and 1920 px.

An intermediate Brief median of 2,504 ms prompted removal of a redundant
lazy resolution for preloaded routes. The final 390 px mock production probe
recorded the following across five cold loads per route. LCP was judged by
the median, and the Landing had one sample above the budget. The CLS observer
uses the largest session-window score during the initial-load observation
window. [Raw samples](lcp-runs.json) · [CLS definition](https://web.dev/articles/cls)


| Route | Median LCP (ms) | Maximum observed CLS |
|---|---:|---:|
| Landing | 2304 | 0 |
| About | 2216 | 0 |
| Today | 2180 | 0 |
| Brief | 2376 | 0 |

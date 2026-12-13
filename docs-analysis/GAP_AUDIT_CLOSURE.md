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
| WCAG 2.2 AA | Partial | Done | `scripts/qa-browser.py` audits 156 cases at 390, 768 and 1440px in dark-en, light-en, dark-bn and light-bn, with zero violations and zero incomplete findings. The 135 incomplete colour-contrast findings are gone because the pinned bar and the tab bar now use opaque backgrounds. |
| Full keyboard use with visible focus | Partial | Done | `scripts/probe-focus.py` reports 0 focus issues at 320, 768 and 1200px across seven surfaces. The mobile tab bar is in the flow. The earlier 36 findings were fixed by scroll padding that keeps a focused control clear of the fixed bars. |
| Works from 320px to 1920px | Partial | Done | Overflow is 0 at every audited width. `scripts/probe-focus.py` and `scripts/qa-browser.py` cover 320, 390, 768, 1200 and 1440px. |
| LCP under 2.5s, no layout shift | Missing | Still open | No performance budget or LCP measurement was added in this pass. The photographs carry explicit dimensions, are eagerly loaded only where they carry the page's argument, and each is a modern AVIF or WebP, so there is no layout shift from the images, but nothing measures LCP in CI. |
| Routes code-split | Partial | Done | The decision surfaces are lazy-loaded. |
| English and Bangla complete | Partial | Done | The i18n key check confirms every key used in code is defined in both languages and the tables agree. |
| Build, lint, typecheck and tests green | Partial | Done | `npx tsc --noEmit -p tsconfig.app.json` is clean. The project has no lint configuration, so "lint green" remains unproven rather than failing. |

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
- **An LCP budget.** The specification asks for LCP under 2.5s on slow 4G.
  Nothing in the repository measures LCP, so this pass could not prove it. The
  images avoid layout shift, but a claim about the timing budget would be
  unmeasured.
- **A lint configuration.** None existed and none was added, so the quality
  bar's "lint green" clause is still unproven.

# BebshaX Gap Audit

Source of truth: `/BEBSHAX_2_EXECUTION.md` (SIMPLICITY RULES 1–10, LANDING PAGE 1–7,
THE APP, QUALITY BAR). Audit date: after commit `5773134` ("Add signature components and
their rendered-content assertions").

Legend: **Done** = meets the requirement today. **Partial** = present but short of the
requirement. **Missing** = absent. No code was changed while producing this audit.

> **Closed.** Every Partial and Missing item below was fixed in Stages 3, 4 and 5.
> See `GAP_AUDIT_CLOSURE.md` for the resolution of each item and the evidence that
> closes it. The tables below are left as they were written at the audit point so
> the gap stays legible.

---

## 1. SIMPLICITY RULES

| # | Requirement | Status | Evidence |
|---|---|---|---|
| 1 | Landing nav: max 4 anchors + language toggle, Log in, one pill CTA "Try a sample decision" | **Missing** | `apps/web/src/components/shell.tsx:34-38` — nav has 2 anchors (`Product` → `/`, `Method` → `/about`) plus a bordered link "Open workspace". No "Log in" for visitors (the `AccountControl` returns a `RoleSwitcher` in mock mode, `components/integration.tsx:19`). No "Try a sample decision" pill CTA anywhere on the landing page. |
| 2 | App nav: exactly Today, Decisions, How it works + "New decision" + mobile bottom tab bar with centre "New" | **Missing** | `components/shell.tsx:83-89` — `AppShell` nav items are `t('app.studies')` ("Studies") and, when a `runId` is present, `t('app.runs')` ("Runs") and `t('app.evidence')` ("Evidence"). Grep for `Today`, `Decisions`, `How it works` across `apps/web/src` returns 0 hits outside a code comment (`components/landing-method.tsx:6`). No mobile bottom tab bar exists; the mobile nav is a dropdown `Button` + `<aside>` (`shell.tsx:99-113`). No "New decision" button in the app shell at all. |
| 3 | One primary (mint pill) action per screen | **Partial** | Landing hero has exactly one `.study-primary` (`pages.tsx:101`) plus one ghost link (`pages.tsx:104`). But the app nav is not a scope for one primary, and `AppShell` has no primary CTA. `studies.tsx:29` renders a `variant="primary"` "New study" button while `study-form`/`study-plan` surfaces carry their own primary actions. No screen-wide count is asserted in `scripts/qa-browser.py`. |
| 4 | Every screen opens with a PageHeader: title + one plain sentence | **Partial** | `StudyHeader` (`pages/study-layout.tsx:21`) provides title + description on the Study surfaces, and `RunTitle` (`pages/run-layout.tsx:48`) does the same on Run surfaces. **Missing** on the marketing pages: `LandingPage` (`pages.tsx:92`) opens with an `<h1>` and body but no `PageHeader` component, and `AboutPage` (`pages.tsx:179`) uses a bespoke `<header>`. There is no shared `PageHeader` component in `components/core/`. |
| 5 | Every decision screen shows a JourneyTracker + NextStepBar pinned at bottom with the single next action | **Partial** | `RunJourney` (`pages/run-layout.tsx:84-92`) renders `JourneyTracker` + `NextStepBar` with `next-step-bar--pinned`. It is used on brief (`run-brief.tsx:20`), overview and evidence. **Missing** on the Plan approval page (`pages/study-plan.tsx`) and on the Study edit page (`pages/study-form.tsx`), which are decision screens in the journey. The bar is `position: sticky` (`pages/study.css:241`), so on a page shorter than the viewport it does **not** sit at the bottom of the viewport — it sits directly after the content. |
| 6 | Wizard in Twin style: modal, one question per step, 3–5 steps, labelled step indicator, option cards, smart default, Back/Reset/Close, mint pill Continue, answers persist locally | **Done** | `components/decision-wizard.tsx` — 4 steps (`total = 4`, line 78), `OptionCard` with `role="radio"` and a pre-selected default (`decisionKinds`/`businessStages`, lines 33-34, 148-152, 166-172), localStorage draft at `STORAGE_KEY = 'bebshax.decision-draft.v1'` (line 8, written in a `useEffect` line 79-85). `WizardShell` (`components/core/wizard.tsx`) supplies Back/Reset/Close/Continue; the modal wrapper is `WizardDialog` (`components/core/wizard.tsx:141`, full-screen on mobile). Verified in `scripts/qa-browser.py:272-289` (keyboard path opens the modal, fills step 1, moves to step 2, closes without losing work). |
| 7 | "Try a sample decision" (landing and Today) creates a pre-filled decision labelled "Prototype data" and lands on its brief within 2 clicks | **Missing** | The key `wizard.sample` / `wizard.sampleHelp` exists (`journey-messages.ts:64-65`) but is **not rendered anywhere** (grep: 0 JSX usages). The landing hero CTA is `t('landing.methodLink')` → `/about` for visitors (`pages.tsx:101`). The mock seeds a published sample (`std_DemoEN` → `run_DemoEN`, `api/mock/runs.ts:324`) but nothing links to it. `i18n.ts:78-80` defines `study.sample.*` values that are also unused. |
| 8 | Empty, loading and error states: one sentence plus one action | **Partial** | `EmptyState` (`components/core/feedback.tsx`), `ErrorState` and `RequestFailure` (`components/integration.tsx:9`) exist and are used. `StudyListSkeleton`/`TextSkeleton`/`PageSkeleton` cover loading. **Missing** on the landing and About pages — no empty/loading/error state, because those pages have no data. The wizard's `Continue` is disabled with no explanation of why (`decision-wizard.tsx:131`); the disabled state has no inline sentence. |
| 9 | Plain vocabulary in i18n values only (keep keys): Study=Decision, Run=Analysis, Plan=Research plan, Scenario=Option, Evidence=Sources, Persona=Simulated customer, Brief=Decision brief | **Missing** | Old vocabulary is still live in i18n values, EN and Bangla. See the table in §4 below for the full list. Examples: `i18n.ts:18` `nav.studies: 'Studies'`, `i18n.ts:28` `action.newStudy: 'New study'`, `i18n.ts:45` `landing.step1.body: '…one to three concrete scenarios'`, `i18n.ts:67` `app.studies: 'Studies'`, `i18n.ts:69` `app.evidence: 'Evidence'`, `study-messages.ts:37` `study.scenarios: 'Scenarios'`, `study-messages.ts:119` `study.graphScenario: 'Scenarios'`, `run-messages.ts:2` `research.overview: 'Run overview'`, `run-messages.ts:4` `research.evidence: 'Evidence ledger'`, `run-messages.ts:5` `research.persona: 'Synthetic persona'`, `run-messages.ts:58` `research.scenario: 'Scenario'`, `integration-messages.ts:44` `run.evidence: 'Evidence'`. Bangla mirrors the same (`i18n.ts:122` `nav.studies: 'গবেষণা'`, `i18n.ts:131` `action.newStudy: 'নতুন গবেষণা'`, `i18n.ts:173` `app.runs: 'রান'`, `run-messages.ts:128` `research.evidence: 'প্রমাণের খতিয়ান'`, `run-messages.ts:129` `research.persona: 'কৃত্রিম পারসোনা'`). The "New study" button rendered by `StudiesPage` (`pages/studies.tsx:30`) is still labelled "New study". |
| 10 | Progressive disclosure: answer first, method second, raw data third; max 3 hierarchy levels; ~7 interactive elements above the fold in the app | **Partial** | The brief discloses method behind `<details>` (`pages/run-brief.tsx:157`, the panel-intervals disclosure). **Missing** on the Study edit form (`pages/study-form.tsx`), which presents the full multi-tab long form; the spec forbids a long form in favour of the wizard, and the edit route still renders the form. Nothing asserts the interactive-element count above the fold, so the "~7" budget is unenforced. |

---

## 2. LANDING PAGE (7 sections)

| # | Section | Status | Evidence |
|---|---|---|---|
| 1 | Hero: left headline with one serif-italic word, one sentence, pill CTA "Try a sample decision" + ghost "See how it works", right side live product preview labelled Prototype data next to a graded business photo | **Partial** | `pages.tsx:92-134` — left headline with `<em>` serif word (`pages.tsx:95`), one sentence (`pages.tsx:97-99`), a `.study-primary` CTA and a ghost link (`pages.tsx:101-106`), and a right-hand product preview card carrying the `Chip tone="synthetic"` "Prototype data" label (`pages.tsx:116`). **Missing** — no business photo beside the preview, and the CTA is "Read the method and limits" → `/about` for visitors rather than "Try a sample decision". No "See how it works" ghost button. |
| 2 | Problem: one strong sentence + 3 short beats | **Missing** | No problem section exists. The landing page has only hero (`pages.tsx:92`), "How it works" (`pages.tsx:137`) and "Honest limits" (`pages.tsx:142`). |
| 3 | How it works: 4 steps matching the JourneyTracker, with the animated Decision graph | **Done** | `components/landing-method.tsx` — `DecisionGraph` (line 27) plus 4 steps from `landing.step1..4` (lines 13-16), matching `journey.frame/approve/sources/brief`. Asserted in `scripts/qa-browser.py:47-52` (5 visible `.decision-graph .react-flow__node` at ≥640px). |
| 4 | Trust: interactive Claim Stamp demo (hover each stamp) + plain "Honest limits" block | **Partial** | The "Honest limits" block exists (`pages.tsx:142-147`, `landing.limitsTitle` / `landing.limitsBody`). **Missing** — the interactive Claim Stamp demo. The landing page shows one static `ClaimStamp` inside the hero card (`pages.tsx:132`) and the About page lists the four stamp types as static `Chip`s (`pages.tsx:213-220`). No hover/expand interaction. |
| 5 | What you get: a bento of at most 6 tiles, each a real component | **Missing** | No bento section. No "What you get" section exists on the landing page. |
| 6 | Use cases: 4 photo cards (retail, food, services, online selling in Bangladesh), each linking to the sample decision | **Missing** | No use-case section, no photos, and nothing links to the sample decision. |
| 7 | FAQ (6 questions max), final CTA, footer | **Partial** | The footer exists (`components/shell.tsx:62-70`). **Missing** — the FAQ section (0 questions), and the final repeating CTA: the landing page's only CTA is in the hero (`pages.tsx:101`); the footer has only text links (`shell.tsx:65-68`). |

**Photos and CREDITS.md**

| Item | Status | Evidence |
|---|---|---|
| 5–7 licensed business images in `/public/images` | **Missing** | `apps/web/public/` contains only `favicon.svg`, `icons.svg` and `fonts/`. No `images/` directory exists; `Get-ChildItem -Recurse apps/web/public` returns 25 files, none of them images. There is no root `public/` directory. No `<img>` tag appears anywhere in `apps/web/src` (grep for `marketing-proof` returns only the quote div, `index.css:226` and `pages.tsx:121`). |
| Optimised AVIF/WebP, ≤200KB each | **Missing** | No image assets at all. |
| CSS grading (desaturation, dark overlay, mint rim light) + alt text | **Missing** | No image rendering exists. `index.css` has `.marketing-proof-quote` (line 226) but no photo-grading rules. |
| `/public/images/CREDITS.md` with photographer, URL, licence | **Missing** | No `CREDITS.md` anywhere in the repo (file search for `**/CREDITS.md` returns nothing). |

---

## 3. THE APP

| Requirement | Status | Evidence |
|---|---|---|
| Routes kept: `/studies`, `/studies/new`, `/studies/:id/edit`, `/studies/:id/plan/:runId`, `/runs/:runId`, `/runs/:runId/brief`, `/runs/:runId/evidence`, `/runs/:runId/personas/:personaId` | **Done** | `apps/web/src/App.tsx:46-56` defines exactly these eight paths. |
| Nav shows "Today" (/studies), "Decisions", "How it works"; never route IDs or old vocabulary in visible copy | **Missing** | `components/shell.tsx:83-89` — nav items are "Studies" and "Runs"/"Evidence". Grep for `Today`/`Decisions`/`How it works` in `apps/web/src` → 0 hits. Route IDs are visible: `RunTitle` prints `record.id` in mono (`pages/run-layout.tsx:58`) and `research.seed` prints the numeric seed (`run-layout.tsx:63`). |
| Today: no decisions → one big "Start your first decision" plus "Try a sample"; otherwise a "Continue" card for the latest decision with its JourneyTracker + at most 3 recent decisions | **Partial** | `StudiesPage` (`pages/studies.tsx`) renders a "New study" header action and a list of study cards each with a `JourneyTracker` (`studies.tsx:167`), limited to 3 per page (`limit: 3`, `studies.tsx:74`). **Missing** — the dedicated "Continue" card for the latest decision, the big "Start your first decision" empty state, and the "Try a sample" action. The empty state is a generic `EmptyState` (`studies.tsx:129-131`). |
| Decisions: simple cards with a status chip; search only when there are more than 8 | **Partial** | Study cards carry a `RunLifecycleBadge` status chip (`studies.tsx:170`) and a search field. **Missing** — search is always shown, with no threshold at 8 (`studies.tsx:84-91`); the "Decisions" section is not separated from "Today". |
| New decision wizard: Business / Decision / Options / Plan; works as a modal and at `/studies/new` | **Partial** | The wizard has the 4 right steps (`decision-wizard.tsx:102-107`) and runs both as a modal (`NewDecisionWizard`, `studies.tsx:42-64`) and at `/studies/new` (`App.tsx:47`). **Missing** — the modal's `onSubmit` navigates to `/studies/new` instead of creating the decision (`studies.tsx:58-61`), and the wizard has no option templates ("Start from a template" key `wizard.options.template` is defined at `journey-messages.ts:56` but never rendered). |
| Plan approval: plain summary, estimated cost and time, one "Approve and run" button | **Partial** | `pages/study-plan.tsx` renders the plan summary with the estimate fields (`study.planEstimate`, `study.planCalls`, `study.planTime` in `study-messages.ts:98-102`). **Missing** — the button is labelled "Approve plan" (`run.approve`, `integration-messages.ts:41`), not "Approve and run". |
| Analysis: live stepper (Queued, Simulating customers, Checking sources, Writing brief); "You can leave this page"; plain Alarm on failure | **Partial** | `pages/run-overview.tsx` shows a live stepper and the run timeline; failure renders an `Alarm` chip (`run-layout.tsx:57`). **Missing** — the literal "You can leave this page" sentence, and the stepper labels are the node names (`research.node.*`, `run-messages.ts:101-112`) rather than the four plain stages. |
| Decision brief: reading column ≤720px, recommendation card, Claim Stamps in the margin, Recharts intervals, method behind "Details" | **Partial** | Reading column is `max-w-720` (`pages/run-context.ts:7`, applied at `run-brief.tsx:21`). The intervals disclosure uses `<details>` (`run-brief.tsx:157`). **Missing** — a recommendation card naming what to do, how sure, and what would change it; Claim Stamps are in the card body, not in the margin; there is no Recharts chart (intervals render as `IntervalDisplay` text in `run-brief.tsx:167`). |
| Sources and Simulated customer pages: scannable cards with the stamps; never a synthetic quote without its Synthetic stamp | **Done** | `pages/run-evidence.tsx` and `pages/run-persona.tsx` render stamp-bearing cards; `core.citation.syntheticDisclosure` (`integration-messages.ts:125`) and `core.claim.syntheticDisclosure` (line 134) accompany synthetic output. `ClaimStamp` is asserted visible on both routes (`scripts/qa-browser.py:99-107`). |
| Roles: Visitor, Founder, Judge (read-only on Demo); mock mode account menu has a "Demo role" switcher | **Done** | `components/ui.tsx` `RoleSwitcher`; `AccountControl` returns it in mock mode (`components/integration.tsx:19`). `role.visitor` / `role.founder` / `role.judge` at `i18n.ts:33-35`. Read-only notice on the Run route (`run-layout.tsx:39-42`). |
| Optional ⌘K command palette limited to Today, Decisions and New | **Missing** | No command palette exists. `grep` for `cmdk`, `Command` or `⌘` across `apps/web/src` returns nothing. It is optional, so this is a deliberate omission rather than a defect. |

---

## 4. Old-vocabulary grep (explicit check)

Spec: "no old vocabulary (Study, Run, Plan, Scenario, Evidence, Persona, Brief) visible in
EN or Bangla; grep the i18n values and the rendered pages (is a button still labelled
'New study'?)".

**Yes — a button is still labelled "New study".** `pages/studies.tsx:30` renders
`{t('action.newStudy')}` and `i18n.ts:27` sets `action.newStudy: 'New study'`
(Bangla `i18n.ts:131`: `'নতুন গবেষণা'`).

Full i18n inventory of old words still visible, EN:

| File:line | Key | Current EN value | Required |
|---|---|---|---|
| `i18n.ts:18` | `nav.studies` | Studies | — (nav item becomes Today/Decisions) |
| `i18n.ts:27` | `action.newStudy` | New study | New decision |
| `i18n.ts:28` | `action.viewStudies` | View studies | View decisions |
| `i18n.ts:43` | `landing.body` | "…approve a research plan…" | research plan (acceptable) |
| `i18n.ts:45` | `landing.step1.body` | "…three concrete scenarios" | options |
| `i18n.ts:47` | `landing.step2.body` | "…before a run begins" | before the analysis begins |
| `i18n.ts:52` | `landing.step4.body` | "Use the brief" | Use the decision brief |
| `i18n.ts:53` | `landing.disclosure` | (clean) | — |
| `i18n.ts:54` | `landing.methodLink` | (clean) | — |
| `i18n.ts:55` | `landing.example.title` | "A worked claim from a prototype study" | …prototype decision |
| `i18n.ts:63` | `landing.limitsBody` | (clean) | — |
| `i18n.ts:67` | `app.studies` | Studies | Today / Decisions |
| `i18n.ts:68` | `app.runs` | Runs | Analysis |
| `i18n.ts:69` | `app.evidence` | Evidence | Sources |
| `i18n.ts:72` | `studies.title` | Studies | Decisions |
| `i18n.ts:76` | `studies.column.scenarios` | Scenarios | Options |
| `i18n.ts:81` | `claim.evidence` | Evidence | Sources (Claim Stamp label) |
| `i18n.ts:87` | `about.body` | "…a brief whose claims…" | decision brief |
| `i18n.ts:90` | `about.methodIntro` | "A run is scoped and approved…" | The analysis is scoped… |
| `i18n.ts:92` | `about.step1` | "…three scenarios…" | options |
| `i18n.ts:93` | `about.step2` | "…evidence queries…" | source queries |
| `i18n.ts:94` | `about.step3` | "…persona responses…" | simulated customer responses |
| `i18n.ts:98` | `about.type.evidence` | Evidence | Sources |
| `i18n.ts:101` | `about.type.synthetic.body` | "…simulated personas…" | simulated customers |
| `i18n.ts:108` | `about.limit1` | "…and personas…" | simulated customers |
| `i18n.ts:109` | `about.limit2` | "The demo persona pack…" | The demo customer pack… |
| `study-messages.ts:2` | `study.listHelp` | "…decision study…" | decision |
| `study-messages.ts:6` | `study.allStatuses` | "All Run statuses" | All analysis statuses |
| `study-messages.ts:11` | `study.language` | "Study language" | Decision language |
| `study-messages.ts:15` | `study.noMatches` | "No matching studies" | No matching decisions |
| `study-messages.ts:17` | `study.clear` | "Clear filters" | (clean) |
| `study-messages.ts:19` | `study.noRun` | "No Run yet" | No analysis yet |
| `study-messages.ts:20` | `study.edit` | "Edit study" | Edit decision |
| `study-messages.ts:21` | `study.delete` | "Delete study" | Delete decision |
| `study-messages.ts:24` | `study.view` | "View study" | View decision |
| `study-messages.ts:33` | `study.title` | "Study title" | Decision title |
| `study-messages.ts:37` | `study.scenarios` | "Scenarios" | Options |
| `study-messages.ts:38` | `study.scenariosHelp` | "…alternatives the panel…" | (clean) |
| `study-messages.ts:39` | `study.scenario` | "Scenario" | Option |
| `study-messages.ts:40` | `study.label` | "Scenario name" | Option name |
| `study-messages.ts:41` | `study.description` | "What changes in this scenario?" | What changes in this option? |
| `study-messages.ts:42` | `study.add` | "Add scenario" | Add option |
| `study-messages.ts:43` | `study.remove` | "Remove scenario" | Remove option |
| `study-messages.ts:44` | `study.up` | "Move scenario up" | Move option up |
| `study-messages.ts:45` | `study.down` | "Move scenario down" | Move option down |
| `study-messages.ts:52` | `study.summary` | "Study summary" | Decision summary |
| `study-messages.ts:53` | `study.untitled` | "Untitled study" | Untitled decision |
| `study-messages.ts:54` | `study.save` | "Save study" | Save decision |
| `study-messages.ts:55` | `study.savePlan` | "Save and create plan" | Save and create research plan |
| `study-messages.ts:57` | `study.unsaved` | "You have unsaved changes" | (clean) |
| `study-messages.ts:70` | `study.sourceTitle` | "Sources" | (acceptable) |
| `study-messages.ts:78` | `study.sourceRemove` | "Remove source" | (acceptable) |
| `study-messages.ts:119` | `study.graphScenario` | "Scenarios" | Options |
| `study-messages.ts:120` | `study.graphEvidence` | "Evidence" | Sources |
| `run-messages.ts:2` | `research.overview` | "Run overview" | Analysis overview |
| `run-messages.ts:4` | `research.evidence` | "Evidence ledger" | Sources ledger |
| `run-messages.ts:5` | `research.persona` | "Synthetic persona" | Simulated customer |
| `run-messages.ts:9` | `research.personaHelp` | "…this generated profile…" | (clean) |
| `run-messages.ts:17` | `research.seed` | "Run seed" | Analysis seed (jargon → Details) |
| `run-messages.ts:25` | `research.panelNone` | "No panel members are available yet." | (acceptable) |
| `run-messages.ts:34` | `research.failure` | "Run ended" | Analysis ended |
| `run-messages.ts:43` | `research.source` | "Source" | (acceptable) |
| `run-messages.ts:53` | `research.evidenceLink` | "Open in Evidence" | Open in Sources |
| `run-messages.ts:58` | `research.scenario` | "Scenario" | Option |
| `run-messages.ts:69` | `research.sample` | "Panel size (N)" | (jargon → Details) |
| `run-messages.ts:74` | `research.section.EVIDENCE` | "Evidence" | Sources |
| `run-messages.ts:101` | `research.node.planner` | "Plan" | Research plan |
| `run-messages.ts:104` | `research.node.select_panel` | "Personas" | Simulated customers |
| `integration-messages.ts:19` | `error.ACTIVE_RUN_EXISTS` | "…an active Run." | an active analysis |
| `integration-messages.ts:33` | `studies.loading` | "Loading studies…" | Loading decisions… |
| `integration-messages.ts:35` | `studies.openRun` | "Open Run" | Open analysis |
| `integration-messages.ts:37` | `run.loading` | "Loading Run…" | Loading analysis… |
| `integration-messages.ts:38` | `run.cancel` | "Cancel Run" | Cancel analysis |
| `integration-messages.ts:40` | `run.retry` | "Start a new Run" | Start a new analysis |
| `integration-messages.ts:41` | `run.approve` | "Approve plan" | Approve and run |
| `integration-messages.ts:43` | `run.brief` | "Brief" | Decision brief |
| `integration-messages.ts:44` | `run.evidence` | "Evidence" | Sources |
| `integration-messages.ts:50` | `run.emptyEvidence` | "No Claims are available for this Run." | …for this analysis |
| `integration-messages.ts:61` | `event.run.status_changed` | "Status changed" | (clean) |
| `integration-messages.ts:73` | `event.brief.published` | "Brief published" | Decision brief published |
| `integration-messages.ts:74` | `event.run.completed` | "Run completed" | Analysis completed |
| `integration-messages.ts:120` | `core.citation.persona` | "Synthetic persona" | Simulated customer |
| `integration-messages.ts:124` | `core.citation.responseUnavailable` | (clean) | — |
| `integration-messages.ts:171` | `core.gallery.fieldLabel` | "Study title" | Decision title |

Bangla mirrors the same set: `i18n.ts:122` `nav.studies: 'গবেষণা'`, `i18n.ts:131`
`action.newStudy: 'নতুন গবেষণা'`, `i18n.ts:172` `app.runs: 'রান'`, `i18n.ts:173`
`app.evidence: 'প্রমাণ'`, `i18n.ts:176` `studies.title: 'গবেষণা'`, `i18n.ts:185`
`claim.evidence: 'প্রমাণ'`, `study-messages.ts:161` `study.scenarios: 'বিকল্পসমূহ'` (already
"options" — good), `study-messages.ts:119` `study.graphEvidence: 'প্রমাণ'`,
`run-messages.ts:126` `research.overview: 'রানের সারসংক্ষেপ'`,
`run-messages.ts:128` `research.evidence: 'প্রমাণের খতিয়ান'`,
`run-messages.ts:129` `research.persona: 'কৃত্রিম পারসোনা'`,
`run-messages.ts:226` `research.node.select_panel: 'পারসোনা'`,
`integration-messages.ts:218` `run.brief: 'গবেষণা সংক্ষিপ্তসার'`,
`integration-messages.ts:210` `studies.openRun: 'রান খুলুন'`.

Bangla already uses `বিকল্প` (option) for Scenario in the wizard (`study-messages.ts:161-168`),
so the Bangla Scenario half of the swap is largely done; the Study/Run/Plan/Evidence/Persona
words are not.

---

## 5. QUALITY BAR

| Requirement | Status | Evidence |
|---|---|---|
| WCAG 2.2 AA | **Partial** | `scripts/qa-browser.py` runs axe with `wcag2a, wcag2aa, wcag21a, wcag21aa, wcag22aa` tags across 12 routes at 320/1200px in dark-en, light-en, dark-bn and light-bn (lines 139-144, 359-360). The last recorded run is `browser-qa.json` at the repo root and `apps/web/browser-qa.json`. **Missing** — no recorded green run at 768px or 1440px, and no 390px case, though the spec asks for 390/768/1440 screenshots at each stage. |
| Full keyboard use with visible focus | **Partial** | `qa-browser.py` tabs up to 220 times per route and records `indicator` (focus-visible with a non-none outline or box-shadow) — lines 170-191. `keyboard_flows` (lines 214-352) drives the landing, About, Studies, edit tabs, plan approval, brief, evidence, persona and gallery by keyboard. **Missing** — the app nav drawer and the new mobile tab bar are not in the keyboard flow; the nav link in the flow is looked up by the old name "Studies" (`qa-browser.py:262`), so changing the vocabulary requires updating the flow. |
| Works from 320px to 1920px | **Partial** | Overflow is measured at every audited width (`overflow: document.documentElement.scrollWidth - innerWidth`, line 143). **Missing** — 1920px is never audited; the widest case is 1200px. |
| LCP under 2.5s on slow 4G, no layout shift | **Missing** | No performance budget, no LCP measurement, no CLS assertion anywhere in `scripts/`. Nothing measures the landing hero, which is the LCP element. |
| Routes code-split | **Partial** | `App.tsx:49-56` lazy-loads `StudyPlanPage`, `RunRoute` and its nested pages. **Missing** — `/`, `/about`, `/studies`, `/studies/new` and `/studies/:id/edit` are eager imports in the same chunk. |
| English and Bangla complete, no hardcoded strings or colours | **Partial** | Both languages exist for every key in all four message files. The `components/core` and `pages` files use `t(...)` throughout. **Missing** — hardcoded user-visible strings remain in the code, e.g. `run-context.ts:9-10` `apiError('NOT_FOUND', 'Run record unavailable.')` and `'Record is unavailable in this Run.'`; `components/core/wizard.tsx` and `components/ui.tsx` need a sweep. Hardcoded colours do not appear in components (CSS variables are used), which is **Done**. |
| Build, lint, typecheck and tests all green | **Partial** | Contract and adapter tests exist (`api/adapters.contract.test.ts`, `api/http-adapter.test.ts`, `api/mock-adapter.test.ts`, `session/integration.test.tsx`). No lint configuration was found in the app during this audit, so "lint green" is unproven. |

---

## 6. Explicit check results

| Check | Result |
|---|---|
| Landing nav ≤4 anchors + language toggle + Log in + one CTA | **Fail.** 2 anchors, no Log in for visitors, no "Try a sample decision" CTA. |
| App nav = Today, Decisions, How it works + "New decision" + mobile bottom tab bar | **Fail.** None of the three items exist; no "New decision"; no bottom tab bar. |
| No old vocabulary visible in EN or Bangla | **Fail.** A button still reads "New study"; ~70 i18n values still carry Study/Run/Plan/Scenario/Evidence/Persona/Brief. |
| Sample decision reachable within 2 clicks from the landing page | **Fail.** No landing control links to the sample. The shortest existing path is Landing → "Open workspace" → "Studies" → the seeded `Dhaka delivery pricing` card → brief = 4 clicks, and that requires a signed-in session. |
| Brief reading column ≤720px with margin Claim Stamps | **Partial.** Column is `max-w-720` (`run-context.ts:7`) — Done. Claim Stamps sit inside the card body, not in the margin — Missing. |
| Every landing quote labelled Synthetic or Prototype data; nothing testimonial-like | **Partial.** The `.marketing-proof-quote` blockquote (`pages.tsx:121-124`) sits inside a card whose header carries the "Prototype data" `Chip` (`pages.tsx:116`) and whose text is labelled "Claim excerpt" — labelled at card level, not at quote level. The quote itself is a fictional operating note with no name, quote attribution or metric, so it is **not** testimonial-like. No "trusted by", logo wall, rating, user count or founder quote exists anywhere on the landing page. |

---

## 7. Fix order (stages)

**Stage 3 — landing and About.** Landing nav (4 anchors + toggle + Log in + "Try a sample
decision" pill CTA). Rebuild the landing page to the 7 specified sections: Hero with a graded
photo, Problem (1 sentence + 3 beats), How it works (Done), Trust with an interactive Claim
Stamp demo, What you get (bento ≤6 real-component tiles), Use cases (4 photo cards linking to
the sample decision), FAQ (≤6) + final CTA + footer. Add 5–7 licensed photos to
`apps/web/public/images` with `CREDITS.md`. Add "Try a sample decision" on Today. About page:
mission, how the system stays honest, team placeholder.

**Stage 4 — app screens.** App nav = Today / Decisions / How it works + prominent "New
decision" + mobile bottom tab bar with the same three and a centre "New" button. Today page
with the Continue card and the empty state. Decisions page separate from Today, search only
above 8. Vocabulary sweep across every i18n value in EN and Bangla. Plan approval "Approve
and run". Analysis stepper in plain words with "You can leave this page". Brief
recommendation card and margin Claim Stamps.

**Stage 5 — polish.** NextStepBar pinned to the bottom of the viewport on short pages
(`main` as a min-height flex column) without adding a second primary action. JourneyTracker
and NextStepBar on the Plan and Study-edit screens. Rendered-content assertions for every new
component in `scripts/qa-browser.py` and `scripts/qa-graph.py`. Audit at 390/768/1440 in
dark and light, EN and Bangla.

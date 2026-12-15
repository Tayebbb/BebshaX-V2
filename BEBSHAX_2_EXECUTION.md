# BEBSHAX EXECUTION

## MISSION
You are the lead engineer and product designer for BebshaX (ব্যবসা), a verifiable synthetic-research copilot that helps early-stage Bangladeshi founders make one business decision at a time. Build the complete frontend in this repo, end to end, autonomously. It must look futuristic and expensive, and be so simple that a first-time visitor never wonders where to click. Wire it to the future backend through a typed API layer so it connects with zero component edits once the backend exists.

Do not ask me to choose between options. Choose, log one line in /handoffs/DECISIONS.md (decision, why), and continue. Stop and ask only if (a) an action is irreversible, or (b) a required input is missing and nothing can proceed without it.

## EDITOR NOTES (you run inside Puku Editor)
- This chat may be summarised mid-run. At the start of every stage, re-read this file, /AGENTS.md and /handoffs/PROGRESS.md before doing anything else.
- Requests are limited per 5 hours, so work efficiently: batch related edits, write one script for screenshots instead of many manual steps, do not re-read large files, and do not repeat searches. If a usage limit stops you, first update /handoffs/PROGRESS.md so the next session resumes exactly where you stopped.
- Puku asks before each MCP tool call. That is expected; continue once approved.
- Use parallel sub-agents for independent work only if this editor supports them; otherwise work sequentially.

## THE TEST (every screen must pass)
- Landing: a stranger can say what BebshaX does within 5 seconds and knows what to click within 10.
- App: every screen answers "Where am I? What is this? What do I do next?" with no docs.
- Fix any screen that has more than one primary action, more than 5 nav items, or a word a founder would not use in conversation.

## SIMPLICITY RULES (these override any other source on structure and visuals)
1. Landing nav: max 4 anchors (How it works, Trust, Use cases, FAQ), plus language toggle, Log in, and one pill CTA "Try a sample decision".
2. App nav: exactly 3 items (Today, Decisions, How it works), a prominent "New decision" button, and one account menu (theme, language, demo role). Mobile: bottom tab bar with the same 3 items and a centre "New" button.
3. One primary (mint pill) action per screen. Everything else is secondary or ghost.
4. Every screen opens with a PageHeader: title plus one plain sentence saying what the screen is for.
5. Every decision screen shows a JourneyTracker (Frame, Approve plan, Review sources, Read brief) and a NextStepBar pinned at the bottom with the single next action.
6. Every question I ask a user is a wizard in the Twin style: modal (full screen on mobile), one question per step, 3 to 5 steps, labelled step indicator, option cards, smart default pre-selected, Back, Reset, Close, mint pill Continue. Answers persist locally so closing never loses work. Never use a long form.
7. First run: "Try a sample decision" (landing and Today) creates a pre-filled decision labelled "Prototype data" and lands the user on its brief within 2 clicks.
8. Empty, loading and error states: one sentence plus one action. Never a blank panel or raw error.
9. Plain vocabulary, changed in i18n values only (keep keys): Study=Decision, Run=Analysis, Plan=Research plan, Scenario=Option, Evidence=Sources, Persona=Simulated customer, Brief=Decision brief. Jargon (intervals, seeds, model names, p-values) goes behind a "Details" disclosure or popover.
10. Progressive disclosure: answer first, method second, raw data third. Max 3 hierarchy levels per screen and about 7 interactive elements above the fold in the app.

## SOURCES OF TRUTH (highest wins)
1. This file.
2. /design/GUIDELINE.md for product, roles, claim types, routes and honesty rules. Its visual rules are superseded by this file.
3. /docs for architecture, API, data and planning.
4. Figma via MCP (https://www.figma.com/make/AEpW3kkxro0dW6qhpBC3xB/ব্যবসা-Styleguide-তৈরি). Use it for layout and content intent, not final visuals. Do not scrape Figma sites with curl.
5. /design/brand (logo kit) and /design/refs (screenshots, if present).
6. /handoffs and the existing repo.
Log conflicts in /docs-analysis/CONFLICTS.md and unknowns in /docs-analysis/ASSUMPTIONS.md. Never invent backend facts. If a folder above is missing, note it and proceed with what exists. Write the short rules (mission, simplicity rules, honesty) into /AGENTS.md and copy it to /CLAUDE.md.

## HONESTY (non-negotiable)
- Mock screens are labelled "Prototype data". Never claim a live backend while the mock adapter is active.
- No invented testimonials, customer logos, "trusted by", user counts, ratings or stats anywhere, landing page included. Proof comes from real product mechanics (the Claim Stamp demo), not social proof.
- Synthetic content always carries the Synthetic stamp. The product is pre-research triage and decision support, never demand measurement. Say so plainly on the landing page.
- Claim Stamp = icon plus text label (Evidence, Synthetic, Assumption, Alarm). Colour only reinforces.
- Photos never carry names, quotes or metrics.

## TOOLS AND SIGN-INS
A setup session should already have configured these in `.puku/mcp.json`. Check what is available at Stage 0 and use what is present:
- shadcn MCP: pull primitives (dialog, command, tabs, sheet, popover, tooltip, accordion, form pieces) from the official registry instead of hand-writing them, then restyle with our tokens.
- 21st MCP: use find for component and section inspiration (wizards, bento grids, hero layouts, FAQ), and check to review key UI files against its design rules. Never call an action that spends paid credits (create, or paid component-code retrieval). If a call says it costs credits, skip it and log it.
- Mobbin MCP: before building each major screen type (wizard, Today, brief reading page, empty states, each landing section), look up 2 to 3 reference patterns. Record each in /handoffs/REFERENCES.md (screen type, pattern, what you borrowed in one line). Reference only: never download, commit or recreate a screen or asset; borrow the pattern, not the layout. If it cannot reach website or landing-page examples, note that and carry on. Do not scrape mobbin.com or any site that blocks agents.
- Figma MCP: layout and content intent.
- Impeccable skill: see DESIGN SKILLS below.
If something is missing, install it yourself from official sources only (package registries and official docs; no unofficial or look-alike packages, no sudo, no curl-pipe-shell). MCP servers go in `.puku/mcp.json` using the VS Code schema (keys `servers` and `inputs`, never `mcpServers`). Dev dependencies and MCP servers only. Log every install in /handoffs/DECISIONS.md.
You cannot log in for me. When a tool needs a sign-in, API key or plan upgrade, print this block in chat and save it to /handoffs/NEEDS_FROM_USER.md:

SIGN-IN NEEDED: <tool>
1. Open: <exact URL, or the exact place in Puku, e.g. Customize > MCPs > Needs Attention > Authenticate>
2. Do: <exact steps>
3. Required plan: <free / Pro / Team>
4. If I skip it: <what is lost>

Then keep working on everything that does not depend on that tool, recheck at the start of each stage, and never block the build on a tool. Never ask me to paste passwords, tokens or keys into chat. Keys are entered only through an editor input prompt or a gitignored file and are never committed. The site must build and run with none of these tools present.

## DESIGN DIRECTION: "FUTURIST LEDGER"
Mood: calm, precise, expensive. A financial terminal reimagined by an editorial studio. Sensibility references: Twin, Futurist-IQ, OMNIUX, Apple, Notion. Borrow craft, never layouts or assets.
- Theme: dark-first, light fully supported, via CSS variables mapped into the Tailwind theme. No hex values inside components.
- Dark: bg #0A0B0D, surface #111214, surface-2 #17191C, surface-3 #1E2024, border rgba(255,255,255,.08), ink #F2F3EF, ink-2 #A4A8A0, ink-3 #6F746C, accent mint #A6FFB4 with accent-ink #06140A.
- Light: bg #F6F7F3, surface #FFFFFF, surface-2 #EEF0EA, ink #0E100D, ink-2 #4A4F47, accent #0F8A4A.
- Claim colours: Evidence #5CC8E0, Synthetic #E8A24B, Assumption #9FB1D6, Alarm #FF8A80.
- Shape: radii 8/14/24/pill. Pill primary buttons. Inputs 48px tall. Touch targets at least 44px.
- Type: Geist (UI), Instrument Serif italic (one accent word per headline), JetBrains Mono (numbers, IDs), Hind Siliguri plus Noto Serif Bengali for Bangla with +0.1 line-height. Scale 12/14/16/18/22/28/36/48/64/80. Self-host and subset the fonts.
- Depth: hairline borders, faint mint glow (max 12% opacity), subtle grid or noise texture. No heavy shadows.
- Motion: cubic-bezier(0.22,1,0.36,1), transform and opacity only, 150 to 400ms, one orchestrated entrance per page, and honour prefers-reduced-motion.
- Signature elements: Claim Stamps in the margin, the Decision graph (React Flow, a decision branching into options), the live analysis stepper, number tickers with intervals.
- Banned: purple-blue or rainbow gradients, blobs, blurred glass, emoji icons, centred hero plus three identical cards, stock-template layouts.
- Logo: use the kit in /design/brand through a single <Logo /> component (swapping it later must be a one-file change). If the kit is missing, use a text wordmark "BebshaX ব্যবসা".

## LANDING PAGE ( / ): seven sections, one idea each, one CTA repeated
1. Hero: a left-aligned headline with one serif-italic word, one sentence, a pill CTA "Try a sample decision" plus a ghost "See how it works". On the right, a live product preview (a real decision brief component with mock data, labelled Prototype data) next to a graded business photo. Prefer a split or asymmetric composition.
2. Problem: the founder's guess-and-hope situation in one strong sentence and 3 short beats.
3. How it works: 4 steps matching the JourneyTracker, with the animated Decision graph.
4. Trust: an interactive Claim Stamp demo (hover each stamp to see what it means) plus a plain "Honest limits" block.
5. What you get: a bento of at most 6 tiles (decision brief, simulated customers, sources, intervals, Bangla and English, shareable read-only link). Each tile is a real component, not an icon plus text.
6. Use cases: 4 photo cards (retail, food, services, online selling in Bangladesh), each links to the sample decision.
7. FAQ (6 questions max), final CTA, footer.
Photos: 5 to 7 licensed business images (a person at work, laptop, cash or payments, shop or market, team). Download from Unsplash or Pexels into /public/images as optimised AVIF or WebP (at most 200KB each), grade them with CSS (slight desaturation, dark overlay, mint rim light), and add alt text. Log photographer, URL and licence in /public/images/CREDITS.md. If downloads are impossible, build properly sized placeholder slots and list exact search terms and sizes in CREDITS.md.
/about uses the same style: mission, how the system stays honest, and the team section left as an editable placeholder with no invented people.

## THE APP
Routes: /studies, /studies/new, /studies/:id/edit, /studies/:id/plan/:runId, /runs/:runId, /runs/:runId/brief, /runs/:runId/evidence, /runs/:runId/personas/:personaId. Keep the route paths. The nav shows "Today" (/studies), "Decisions", "How it works". Never put route IDs or old vocabulary in visible copy.
- Today: if there are no decisions, one big "Start your first decision" plus "Try a sample". Otherwise show a "Continue" card for the latest decision with its JourneyTracker, plus at most 3 recent decisions.
- Decisions: simple cards with a status chip. Add search only when there are more than 8.
- New decision wizard: Business (what you sell, where, stage), Decision (option cards: pricing, launch, channel, hire, other), Options (1 to 3, with templates), Plan (summary of cost and time, approve). It works as a modal and also at /studies/new.
- Plan approval: a plain summary, an estimated cost and time, and one "Approve and run" button.
- Analysis: a live stepper (Queued, Simulating customers, Checking sources, Writing brief). Say "You can leave this page" and show a plain Alarm on failure.
- Decision brief: a reading column of at most 720px. A recommendation card at the top says what to do, how sure we are, and what would change it. Claim Stamps sit in the margin, and Recharts charts show intervals rather than point estimates. Method is behind "Details".
- Sources and Simulated customer pages: scannable cards with the stamps. Never show a synthetic quote without its Synthetic stamp.
- Roles: Visitor, Founder, Judge (read-only on the Demo workspace). In mock mode the account menu has a "Demo role" switcher. In live mode, role comes from auth.
- Optional ⌘K command palette limited to Today, Decisions and New.

## BACKEND READINESS
If a typed API layer already exists and the contract tests are green, keep and extend it. Otherwise build:
- zod schemas plus openapi.yaml derived from /docs, one interface per domain, a MockAdapter and an HttpAdapter selected only by VITE_API_MODE=mock|live.
- TanStack Query hooks, a normalised AppError (EN and Bangla), auth and roles, polling or SSE for analysis status, and a dev-only API inspector.
- Contract tests, plus npm run test:contract:live to run them against a real backend.
- /docs-analysis/INTEGRATION.md explaining how to switch to live and what each endpoint maps to.
Switching modes must need zero component edits.

## QUALITY BAR
WCAG 2.2 AA, full keyboard use with visible focus. Works from 320px to 1920px. LCP under 2.5s on slow 4G, no layout shift, routes code-split. English and Bangla both complete, with no hardcoded strings or colours. Build, lint, typecheck and tests all green.

## DESIGN SKILLS
If the impeccable skill is loaded in this editor, use it as the review layer. At the end of each stage run its critique and audit commands on the screens you built, fix what they flag, and run polish before the final report. Whether or not the skill loads, run npx impeccable detect on the built pages and fix anything it reports. A skill never overrides the tokens, simplicity rules or honesty rules in this file. If a skill's advice conflicts with them, follow this file and log the conflict in /handoffs/DECISIONS.md.

## HOW TO WORK
Maintain /handoffs/PROGRESS.md as your memory: current stage, done, next, decisions. After any summary, restart or usage-limit stop, read it and /AGENTS.md first, then continue.
- Stage 0, Audit: read the docs, repo, guideline, Figma and refs. Run the tool check from TOOLS AND SIGN-INS and print any sign-in blocks. Write INTEGRATION, ASSUMPTIONS and CONFLICTS, plus the plan.
- Stage 1, Foundation: tokens, fonts, i18n, layout shell, nav, API layer, shared components (WizardShell, OptionCard, JourneyTracker, NextStepBar, PageHeader, EmptyState, ClaimStamp, Logo).
- Stage 2, Guided flows: the wizard, the sample decision, and the plan to analysis to brief journey.
- Stage 3, Landing and About.
- Stage 4, Remaining app screens.
- Stage 5, Polish and QA.
Commit after each stage with a clear message. At the end of every stage, verify visually: run the app, screenshot with Playwright at 390, 768 and 1440 widths, in dark and light and in EN and Bangla, and fix anything broken or generic before moving on.
Finish with /docs-analysis/USABILITY_TEST.md. Write 5 first-time-user tasks (start the sample decision, find the brief, see why a claim is labelled Synthetic, switch to Bangla, start a new decision). Click through each in Playwright, count clicks, and fix anything that takes more than 3 clicks or leaves a user unsure what to do next.

## FINAL REPORT (max 15 lines)
The commands to run in mock and live mode, the route list, up to 8 key decisions you made, open assumptions, any sign-ins still waiting in /handoffs/NEEDS_FROM_USER.md, and anything you could not finish.

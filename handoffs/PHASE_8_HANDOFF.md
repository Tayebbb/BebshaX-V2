# Phase 8 handoff: Run and research artifact routes
Status: COMPLETE

## What was built (files and folders, one line each)

- `apps/web/src/pages/run-layout.tsx` and `run-context.ts` provide the shared Run route, session boundary, Run snapshot, resumable event subscription and navigation.
- `apps/web/src/pages/run-overview.tsx` shows the workflow, timeline, budget, Panel roster, Run outcomes, approval entry, cancellation, replay and publication status.
- `apps/web/src/pages/run-brief.tsx` and `run-claims.tsx` show the published Brief, stamped Claims and verification states, withheld claims, contradictions, validation tasks, simulated intervals and Markdown export.
- `apps/web/src/pages/run-evidence.tsx` implements cursor-based claims and Source filtering, a claim detail pane, the shared citation viewer and record links.
- `apps/web/src/pages/run-persona.tsx` shows the generated profile, per-field provenance, attributed pack metadata and filterable stored responses.
- `apps/web/src/run-messages.ts` and `apps/web/src/pages/study.css` provide English and Bangla UI copy, Run styling and responsive 720 px reading layouts.
- `handoffs/screens/phase8/` contains 18 mock browser captures.

| Route | Screen component |
| --- | --- |
| `/runs/:runId` | `RunRoute` → `RunOverview` |
| `/runs/:runId/brief` | `RunRoute` → `RunBrief` → `BriefDocument` |
| `/runs/:runId/evidence` | `RunRoute` → `RunEvidence` → `ClaimList` and `EvidenceDetail` |
| `/runs/:runId/personas/:personaId` | `RunRoute` → `RunPersona` → `PersonaRecord` |

## Key decisions and why

- The Founder authorizes publication by approving the plan. The Run continues through execution and verification, and the service publishes the immutable Brief automatically. The UI exposes the Brief once the Run snapshot is published.
- The nested Run routes share one Phase 4 `useRunProgress` instance for a Run. Switching artifacts preserves that event connection. On reload the hook starts with the snapshot and resumes after its saved sequence.
- Brief rows show the backend Claim Stamp, verification label and structured provenance. Unsupported, contradicted and unknown claims display under Withheld claims. Published prose that refers to claims waits for resolved, displayable references before appearing.
- Simulation and regional proxy disclosures accompany Persona records and panel findings. The displayed panel intervals qualify uncertainty within the simulation and show the confidence level and sample size. IDs, seeds and fingerprints use the monospaced token.
- Judge reads use the same route components with validated Workspace permissions. Cross-Workspace and mismatched Run/Claim lookups use the unavailable state.

## Assumptions added (also logged in ASSUMPTIONS.md)

- A-024 defines source filtering through resolved Chunk citations and the rules for external source links.
- A-025 defines the Brief's withheld-claim presentation and its use of the documented publication gate.
- A-026 covers pack ID and fingerprint matching for attribution and Scenario labels for stored responses.

## Deviations from GUIDELINE.md, docs or Figma (and why)

- The checkout has no root `CLAUDE.md`. Followed the supplied agent instructions and used the Phase 1 verified Figma Make archive for the four Run screens.
- The API provides cited Chunks and offsets, so Evidence displays the exact stored passage. A full Source document view would need another read operation.
- The Persona view shows recorded responses and provenance. The Make interview transcript has no corresponding history read operation in the contract.
- The combined Panel Stats projection supports intervals, deltas and robustness verdicts. The Brief presents those values in its reading column with an expandable detail section. See the [conflict record](../docs-analysis/CONFLICTS.md).

## Changes to earlier work

- Replaced the provisional Phase 4 Run pages with lazy nested routes and added the Persona route. The Phase 7 plan review and its approval navigation still use the same Run links.
- Reused the Phase 5 Claim Stamp, Citation Viewer, Interval Display, and feedback components. Extended the Phase 7 V2 visual scope to the Run routes.
- Added `useClaimPages`, `useClaimDetails`, and `useSourcePages` to the Phase 3 hook layer with the existing cache prefixes. The API operation registry, adapters, request/response schemas, and Phase 4 progress reducer are unchanged.

## How to run and verify (exact commands, routes, env vars)

- From the repository root run `npm --prefix apps/web ci` and `$env:VITE_API_MODE='mock'; npm --prefix apps/web run dev -- --host 127.0.0.1`. Use the port printed by Vite.
- Run `npm --prefix apps/web run lint`, `npm --prefix apps/web run typecheck`, `npm --prefix apps/web run build`, `npm --prefix apps/web test`, `npm --prefix apps/web run contract:openapi -- --check`, and `python contracts/validate.py`.
- For a new Founder lifecycle open `/studies?role=founder&state=dark-en`, start a plan from `std_PersonalEN`, confirm approval and reload the returned Run URL during execution. Wait for Published, open the Brief, then follow a claim into Evidence or a member from the Run roster.

| State | Mock route or action |
| --- | --- |
| Published English and Bangla Briefs | `/runs/run_DemoEN/brief?role=judge&state=light-en` and `/runs/run_DemoBN/brief?role=judge&state=dark-bn`. The Demo Briefs include supported, partial, contradicted and unsupported records. |
| Source and cite filtering | `/runs/run_DemoEN/evidence?role=judge&type=EVIDENCE&source=src_DemoEN&claim=clm_DemoEN1`. Open the citation for the exact quotation and offsets. Adding a URL Source in the Founder sandbox exercises the external link. |
| Persona and variant | `/runs/run_DemoBN/personas/per_Prototype01?role=judge&state=light-bn`. The baseline and sensitivity variants have responses. The alternative-model filter exercises an empty view. |
| Failed Run and absent publication | `/runs/run_DemoBudget?role=judge` and its `/brief` child show the degraded budget failure and unavailable publication. |
| Playback | `/runs/run_DemoReplayBN?role=judge`. Select Play recording. |
| Cross-Run or Workspace denial | As Judge open `/runs/run_PersonalEN` or `/runs/run_DemoEN/evidence?claim=clm_DemoBN1`. |
| Contract violation | `/runs/run_DemoEN/brief?role=judge&apiOperation=getBrief&apiError=CONTRACT_VIOLATION`. Remove the fault query and retry. |
| Loading and reconnect | `/runs/run_DemoPlanBN?role=judge&apiOperation=streamRunEvents&apiError=NETWORK`. Observe the snapshot loading state, then remove the fault and reconnect. |
| Unavailable citation | In a disposable Founder tab, remove the seeded operating-note Source from `std_PersonalEN`. Open `/runs/run_PersonalEN/evidence?claim=clm_PersonalEN1`. A fresh tab restores seed data. |

## Known issues and open questions for the human

- Browser verification used the mock adapter. A deployed backend and Firebase session were outside this verification.
- The timeline shows events received since the current snapshot. A terminal snapshot alone does not supply historical frames. Use an explicit replay for the full recorded sequence.
- Build emits the React compiler-runtime directive advisory. The production build succeeds.

## What the next phase must know (APIs, names, conventions, gotchas)

- `RunRoute` provides `useRunRecord()` to all four child routes. Use `record.status` for persisted artifact availability and `view.run.status` for timeline and replay state.
- E13/E17 provide the snapshot and frames, E15/E16 handle cancellation/replay, E18/E19 serve the immutable Brief, E20/E21 serve claims and resolved citations, E08 supplies Source metadata, E22–E24 serve the panel, stats and responses, and E27 supplies pack attribution.
- Evidence's `claim`, `type` and `source` query parameters are shareable. Source filtering searches loaded Claim pages and can continue through more pages. Claims with unavailable Chunk targets cannot be matched to a Source.
- UI text stays in `run-messages.ts` and the existing catalogs. Fixture and service text retains the underlying record language.

## Verification results (build/lint/typecheck/tests, screenshots path)

- Production build, lint, typecheck, OpenAPI drift check, all 20 Vitest tests, and the validator for all 153 event fixtures plus agent and tool fixtures passed.
- Chromium and Playwright passed plan approval, mid-Run reload and automatic publication, published and withheld claims, Markdown export, exact citation and offsets, source and type filters, Source link-out, missing provenance, Persona identity and response filters, empty records, replay, snapshot loading, stream reconnect, budget failure, permission denial, and contract error recovery.
- Captured 18 screenshots in [screens/phase8](screens/phase8/) at 320, 390 and 1440 CSS px with both themes and languages represented. Verified horizontal overflow at the mobile widths and inspected the desktop and mobile reading layouts.

# Phase 1 handoff: Audit and mapping
Status: PARTIAL
## What was built (files and folders, one line each)
- `docs-analysis/SYSTEM_MAP.md` maps the stack, services, entities, lifecycle, access, verification and wire contracts.
- `docs-analysis/COVERAGE.md` maps all ten product routes, their actions, 29 HTTP method/path pairs and all v1 Run event types.
- `design/FIGMA_INVENTORY.md` records the Make routes and frames, page and shared components, color variables, other token discrepancies and asset provenance.
- `design/assets/favicon.png` is the original Make favicon.
- `docs-analysis/CONFLICTS.md` and `docs-analysis/ASSUMPTIONS.md` carry the source decisions and unresolved items.
- `handoffs/PHASE_1_HANDOFF.md` records this audit and Phase 2 review items.

## Key decisions and why
- Use `design/GUIDELINE.md` for product UX and `docs/` for backend behavior. Use the checked-in schemas for typed events and agent payloads. The HTTP inventory is a proposal pending OpenAPI.
- Used Figma MCP for the source manifest, the rendered Make preview for screen evidence and the supplied Make ZIP for source inspection and the original favicon. The archive remained outside the repo.
- Inventory the extra `/_styleguide` route as reference material. The ten guideline routes define the product.

## Assumptions added (also logged in ASSUMPTIONS.md)
- A-001 keeps the documentation setup and the requested audit under the existing Phase 1 slot.
- A-002 treats rendered Make sections and states as frames for route inventory.
- A-003 maps placement from Make where the contract defines the operation but leaves the UI location open.
- A-004 uses static About content pending an explicit API access policy.

## Deviations from GUIDELINE.md, docs or Figma (and why)
- The checkout has no root `CLAUDE.md`. Used the handoff protocol in the supplied instructions and local `AGENTS.override.md`, alongside root `AGENTS.md`. The Make ZIP's `CLAUDE.md` delegates to that archive's Make-specific `AGENTS.md`.
- Figma MCP returned project resource links for the Make file. This session could read the manifest and preview but could not dereference the ten hashed PNG links. The ZIP contained one asset, the exported PNG favicon, and no standalone SVG.
- Native Figma Design nodes and variable collections remain unverified. The supplied Make URL exposes generated web code, so the audited variables are Make CSS variables. See `design/FIGMA_INVENTORY.md` for checked reference details and discrepancies.

## Changes to earlier work
- Updated the existing Phase 1 handoff from commit `d6bede1` to include the audit. Kept the previous setup evidence in that commit, preserved the guideline and normative docs, and extended the existing conflict and assumption records.

## How to run and verify (exact commands, routes, env vars)
- From the repository root, run `python contracts/validate.py` and `git diff HEAD~2 HEAD --check` after the two audit commits. No environment variables are required.
- In PowerShell, run `Get-FileHash -Algorithm SHA256 -LiteralPath design/assets/favicon.png`. The expected hash is `E83DFB12D209C2DA1390E424398F81E745992339073F7E6EF38AE8B5AEA1B522`.
- Read the route map starting at `docs-analysis/COVERAGE.md`. The checkout has no app server or local product routes. The Figma preview is the reference used for visual inspection.

## Known issues and open questions for the human
- Before Phase 2, review whether there is a separate Figma Design file or whether the Make source is definitive. Supply a Design link or the ten additional image resources if native layer metadata, variables or those assets are required. The Make route and CSS audit is ready for review.
- Confirm Firebase providers and Demo entry, the public About data source, and which P1 surfaces should be functional in the prototype. Resolve claims and methods copy for the placeholder About frame and the unsourced landing specimens.
- Confirm HTTP behavior before live wiring, especially plan version and If-Match, Source readiness/retention, Study filtering and summary data, Interview reads and authenticated SSE. Review endpoint and screen gaps in `COVERAGE.md`.

## What the next phase must know (APIs, names, conventions, gotchas)
- **Lifecycle.** Study has an edit version and no status enum. Run success path is `PLANNING → AWAITING_APPROVAL → QUEUED → RUNNING → VERIFYING → PUBLISHED`. The first five are active, with one active Run per Workspace. Other terminal states are `CANCELLED`, `BUDGET_EXCEEDED`, `FAILED_POLICY`, `FAILED_VALIDATION`, `FAILED_LLM_OUTPUT`, `FAILED_PROVIDER`, `FAILED_INSUFFICIENT_DATA` and `FAILED_INTERNAL`. Modes are `LIVE/LOCAL/FAKE/REPLAY`, with a separate `degraded` flag. Approval gates evidence and Panel spend. Publish follows verification automatically.
- **Role matrix.** Visitor reads Landing/About. Signed-in Founder reads and writes the owned PERSONAL Workspace and reads DEMO. Judge reads seeded DEMO only while in that Workspace. Only the authorized writable Workspace creates/edits/deletes Studies and Sources, starts/approves/cancels Runs, creates a replay or writes an Interview. Firebase bearer identifies the principal. Cross-Workspace reads and writes return 404. DEMO writes return `READ_ONLY_WORKSPACE`.
- **Claim schema.** Draft `{ref,type,section,text,citations[],hypothesis_id?}`. Persisted `{id,run_id,type,section,text,support,robustness?,node}`. Types are `EVIDENCE/SYNTHETIC/ASSUMPTION`. Support is `SUPPORTED/PARTIAL/UNSUPPORTED/CONTRADICTED`. Robustness is `STABLE/FRAGILE/INCONCLUSIVE` or null. Citations resolve `CHUNK/PANEL_STAT/RESPONSE`; stored source spans preserve quotes and offsets. Evidence needs a resolving exact Source Chunk. Synthetic Claims use panel provenance. Deterministic failure outranks Critic output. Withhold unsupported/contradicted findings and surface their gaps. Alarm is a provenance-linked UI stamp.
- **Integration.** Feature hooks over shared API interfaces. Mock adapters draw from consistent fixture data and show `Prototype data`. Retain simulation, proxy, Replay and degraded disclosures. Use EN/Bangla keys, typed resource IDs from ADR 0001 and JSON contract enums. Load the Run snapshot before subscribing at `last_seq`; apply ordered deduplicated events and resume from the last applied sequence. Unknown event types are tolerated within v1.

## Verification results (build/lint/typecheck/tests, screenshots path)
- Read all six files under `docs/`. Cross-checked the planned endpoint table, product routes, v1 states and events, and reviewed the Make source against all ten preview routes.
- Contract validator passed 153 events in four streams and all agent/tool fixtures. Scoped audit paths passed the staged whitespace checks. PNG signature, dimensions and SHA-256 matched the Make archive.
- Documentation and asset audit. Application build, lint and typecheck were outside scope. Preview measurements and source observations are in the inventory. Screenshot files were not produced.

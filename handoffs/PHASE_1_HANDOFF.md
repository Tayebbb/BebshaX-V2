# Phase 1 handoff: Design and architecture documentation
Status: COMPLETE
## What was built (files and folders, one line each)
- `design/GUIDELINE.md` preserves the supplied BebshaX Product and Interface Guidelines.
- `docs/ARCHITECTURE.md` describes the system boundaries, access, research workflow and implementation status.
- `docs/DATA_AND_API.md` describes domain records, provenance, planned HTTP integration and the event stream.
- `docs-analysis/ASSUMPTIONS.md` records how this handoff was numbered.
- `docs-analysis/CONFLICTS.md` records conflicts across the guideline, planning docs and contracts.
- `handoffs/PHASE_1_HANDOFF.md` records the documentation setup and verification.
## Key decisions and why
- Summarized existing planning and checked-in contracts to give implementers a starting point under `docs/`.
- Preserved the guideline byte for byte so it remains the reference for UI decisions.
## Assumptions added (also logged in ASSUMPTIONS.md)
- A-001 treats this setup as the first numbered handoff.
## Deviations from GUIDELINE.md, docs or Figma (and why)
- The guideline is unchanged. The [conflict log](../docs-analysis/CONFLICTS.md) records how the UI and backend sources apply. No Figma frames were needed for this documentation setup.
## Changes to earlier work
- Added documentation alongside the existing planning, ADR, contracts and service files.
## How to run and verify (exact commands, routes, env vars)
- From the repository root, run `python contracts/validate.py` and `git diff --cached --check` before committing.
- In PowerShell, run `Get-FileHash -LiteralPath design/GUIDELINE.md` and compare the SHA-256 hash with the supplied attachment. No routes or environment variables are needed.
## Known issues and open questions for the human
- The HTTP endpoint inventory is a proposal. The OpenAPI file and integrated production adapters are pending.
## What the next phase must know (APIs, names, conventions, gotchas)
- Follow the guideline for UI labels and routes, ADR 0001 for resource IDs, and the checked-in schemas for events and agent payloads.
- The Alarm stamp has a UI role. The three persisted Claim kinds continue to follow the schema.
## Verification results (build/lint/typecheck/tests, screenshots path)
- Attachment and saved guideline SHA-256 hashes matched.
- Contract validation passed for 153 events across four streams and all agent and tool fixtures.
- Documentation-only change. No application build, lint, typecheck or screenshots were required.

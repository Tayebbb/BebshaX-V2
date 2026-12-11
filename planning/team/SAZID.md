# Sazid — Infrastructure, Integration, Verification & Release

**You own:**
- `infra/**`, `e2e/**`, `.github/**`, `compose.yaml`, `Makefile`, `.env.example` and `docs/costs.md`.
- `services/core/bebshax/jobs/**`, `demo/**` and `obs/**`.
- `submission/**` (the CloudCamp dossier: field drafts, claims-review checklist, deadline screenshot).
- The ADR folder curation and the integration checkpoints IC-0…IC-5.

**Tasks (09 §1):** C-00, SUB-01, INF-01…INF-11, EV-01, EV-04, EV-05, EV-06, EV-07, DM-01. That is about 104 h.

**Fixed dates (02 §1.1):** **14 Dec 23:59 BD** finalist submission (hard); 22 Dec freeze; 23–25 Dec rehearsals; **26 Dec** Congress Day at DIU Ashulia.

**Added (10 §11):** AX-INF-00, 1 h, confirm scoring categories and eligible tools with organizers alongside C-00; keep the evidence ledger.

## What you build

| When | What |
|---|---|
| First | **C-00** Day-0 confirmation (the rules are already verified in 02 §1): shortlist status, track, demo slot, venue network, Prompt Challenge, quotas |
| By 14 Dec | **SUB-01** submission dossier: every required and optional field (02 §1.4), truthful. Run a claims review against the repo: each technique is "implemented" (with path) or "planned" (BR-16). Fake or simulated claims risk disqualification. |
| Next | Repo skeleton, CI and local env, which unblock everyone (07 §1–§4) |
| Then | Postgres job queue and worker loop (ADR-003; 04 §5), staging on Cloud Run with deploy-on-merge, observability (ADR-009) |
| Later | E2E harness, eval harness, golden edge suite (EV-04), REPLAY engine and demo seed, chaos, latency, security, production with rollback, the **venue fallback laptop** (INF-11: offline stack + Ollama, labelled degraded) and the demo itself (08 §7) |

## Inputs

- Contracts (C-01, C-02) for the contract CI.
- API and SSE (BE-04/05), the agent skeleton (AI-03) and the run view (FE-04) for E2E.
- Recorded runs (BE-07, AI-08) for REPLAY.

## Rules you must enforce

- Images are built once and promoted by digest. Migrations are expand-then-contract and run as a job (07 §3).
- Secrets live only in Secret Manager. Run gitleaks and dependency audits; high or critical findings fail the build.
- `/readyz` reflects real dependencies (07 §5).
- **No demo auth bypass** (ADR-006). The fault flag is admin-only, environment-gated and recorded as an event (EV-06).
- REPLAY is always badged and never presented as live (BR-12). Evals exclude degraded runs (08 §1).
- Report measured numbers only, with the commit SHA. **Do not invent prices**; record verified pricing at C-00 (07 §5).

## Outputs and acceptance

- **11 Dec (M0):** `make up` works on a clean machine; Day-0 answers recorded.
- **14 Dec (M1):** submission filed before 23:59 BD, with a screenshot stored.
- **~16 Dec (IC-2):** a FAKE E2E run on staging on every merge.
- **~21 Dec (M3):** the EV-07 security suite (incl. `/mcp`) reports 0 failures; E1–E10/E14 pass.
- **22 Dec (freeze):** rollback rehearsed in ≤ 5 min; NFR-1 measured; the laptop runs the demo study offline.
- **23–25 Dec (M4):** ≥ 20 rehearsals with ≥ 95% success (NFR-3).

## Do not touch

- Feature code in `api/`, `domain/`, `data/`, `evidence/`, `ml/`, `agents/`, `llm/` and `apps/web`.
- File bugs with the owner. Your tests may call public interfaces only.

## Partners

You work with everyone. Pantha reviews most of your infrastructure work, and Samprity reviews the eval harness, observability, REPLAY, the venue laptop and the SUB-01 AI claims. Samprity owns the video (SUB-02), with FE-01 mock screens supplied by Tayeb; you sign off before upload.

## First three tasks

1. C-00 (today).
2. INF-01, INF-02, INF-04 (unblock everyone).
3. SUB-01 (due 14 Dec 23:59 BD).

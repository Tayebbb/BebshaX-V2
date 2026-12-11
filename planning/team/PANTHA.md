# Pantha — Core Backend, Data, Evidence & Persona ML

**You own:**
- `services/core/bebshax/api/**`, `domain/**`, `data/**` (including Alembic), `evidence/**` and `ml/**`.
- `contracts/openapi.yaml`.
- `evals/selector/**` and `evals/retrieval/**`.

**Tasks (09 §1):** C-01, BE-01…BE-07, ML-01…ML-07. That is about 108 h, and **you are on the critical path** (C-01 → BE-01 → BE-06). BE-08 (interview API) is an unscheduled stretch task.

**Fixed dates:** 14 Dec 23:59 BD submission; 22 Dec freeze; 26 Dec Congress Day.

**Added (10 §11):** AX-BE-06, 2 h, deterministic simulation-quality flags (P2, cut first if the critical path slips).

## What you build

- **Data:** the REST API and the data model (06 §2, §4) with workspace-scoped authorization (404 on foreign resources), the run state machine and idempotency (04 §5), and SSE (ADR-010).
- **Evidence store:** an SSRF-safe fetcher and FTS+pgvector hybrid search (ADR-005, 07 §6).
- **Brief:** PublishGate, citation resolution and Markdown export.
- **Persona ML:** pack build, the `bn_in_proxy` Bengali-speaking India pack (ML-06; every card carries `region_label`, BR-15), lexical selector and the relevance evaluation incl. 10 Bangla/Banglish briefs (05 §4, 08 §2).
- **Retrieval eval** (ML-07): recall@8 for FTS vs hybrid vs contextual headers (ADR-005).
- **Deterministic statistics and robustness verdicts** (05 S3–S4).

## Inputs

- C-00 decisions (Sazid), including the embedding dimension.
- Job runner (INF-05, Sazid). Your run endpoints enqueue jobs and never execute workflows in the request.
- Tool signatures and agent schemas (C-02, Samprity). Your `ml/`, `evidence/` and `domain/brief` functions implement them.
- Gateway `embed` tier (AI-02, Samprity). Use FTS-only until it lands.

## Rules you must enforce

| Area | Rules |
|---|---|
| Inputs and IDs | BR-5, BR-8, BR-9 validation; server-owned IDs; HTML stripped |
| Publishing | BR-2/3/4/6 in PublishGate: no uncited EVIDENCE, no padding, strip ungrounded sections |
| API conventions | Every query workspace-scoped through the repository helper; cursor pagination; error envelope; If-Match; Idempotency-Key (06 §3) |
| Statistics | Byte-identical output for the same inputs and seed (NFR-4) |
| Selector | Selection abstains rather than pads. NMF is an ablation only, unless ML-03 shows otherwise (ADR-008). |
| Persona data | Only CC-BY persona data, with attribution (06 §8); pinned dataset revisions; the proxy label is data, not UI copy (BR-15) |

## Outputs and acceptance

Acceptance criteria are per task in 09 §1. The key gates are:
- **11 Dec (M0):** OpenAPI is merged and approved by Tayeb and Samprity.
- **~16 Dec (IC-2):** the FAKE run passes through real APIs and SSE.
- **~18 Dec (M2):** the proxy pack is built and selectable; a LIVE Bangla run publishes.
- **~21 Dec (M3):** E1–E10 and E14 pass (EV-04, run by Sazid). The selector report has κ and nDCG with CIs.

## Do not touch

- `agents/`, `llm/`, `tools/registry.py` (Samprity).
- `jobs/`, `demo/`, `obs/`, `infra/`, `e2e/` (Sazid).
- `apps/web` (Tayeb).
- Event and agent schemas, where you are a required reviewer.

## Partners

| Partner | Topic |
|---|---|
| Samprity | Tool contracts, PublishGate ↔ Synthesizer, second labeller, MCP reuse of your tools (AI-13) |
| Tayeb | API shapes and errors; you review BIZ-01 (business numbers must trace to sources) |
| Sazid | Migrations in CI and deploy, jobs table, security suite, golden edge suite (EV-04) |

## First three tasks

1. C-01: OpenAPI. Unblocks Tayeb.
2. BE-01: schema and migrations.
3. ML-01 then ML-06: persona packs, in parallel.

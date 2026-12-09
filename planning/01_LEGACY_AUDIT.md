# 01 — Legacy Audit & Knowledge Preservation

Source: `github.com/Tayebbb/BebshaX` @ `23ec69d799cf26c2d042205b1f77b3abf2b0afad` (954 tracked files). Read-only clone; nothing modified.
Evidence labels: **V** = VERIFIED in source or artifact, **D** = DOCUMENTED (claim found only in docs), **I** = INFERRED, **U** = UNKNOWN. IDs (L*, M*, A*, P*) refer to the audit evidence ledger kept in the session workspace. This file holds the authoritative excerpts.

## 1. What the legacy system actually is

| Area | Finding | Label / ref |
|---|---|---|
| Purpose | Synthetic-persona business research. A CPU TF-IDF/NMF model selects synthetic "source personas", which then feed interviews, behavioral simulation, segmentation and reports. | D L1 |
| Real research question | Aggregating free LLM providers and routing across them. Not business decision quality. | D L2 |
| Backend | FastAPI, Python 3.12, async SQLAlchemy, 36 Alembic migrations, pgvector. About 15 router groups, including payments (Stripe), AI review, demo lab and diagnostics. | V P1, D L15 |
| Frontend | React 18 + Vite + TS. Custom navigation context instead of a router. Bespoke mock store, Radix, GSAP. | V P6 |
| Hosting | Render (Docker API), Vercel (SPA with an /api rewrite), Neon Postgres. | V P7 |
| Tests | 1,639 backend, 293 frontend and 298 ML tests, rated "READY WITH RESERVATIONS". | D L10 |
| Docs | Heavy sprawl: PROJECT_CONTEXT 18 KB, SUMMARY.md 103 KB, project_summary 63 KB. | V L15 |

### Execution paths traced in source

- **Persona ML.** The pipeline runs normalize → dedupe → seeded identity-disjoint split → fit on train → select on val → evaluate on test (`ml_persona/src/bebshax_persona_ml/{data.py,pipeline.py}`; V M1).
  - Model: TF-IDF (8,000 features) + NMF (32 topics) blend. Selection uses an MMR redundancy penalty and seeded temperature sampling without replacement. It applies hard age bounds and identity exclusions, and abstains when every score is zero (V M2).
  - Artifacts: JSON+NPZ (no pickle), about 34 MB, with a revision hash. They are **not in git**, so a fresh checkout cannot select personas. The loader also requires an exact numeric-library version (V M3, D L11).
- **LLM layer.** `PoolRouter` builds candidates, then falls back and applies cooldowns.
  - Adapters: OpenRouter, Ollama, Freellmpool, Fake. `providers.toml` lists keyless aggregators (Pollinations, OVH, LLM7, Kilo) (V A1).
  - It defines 18 task types and 13 failure kinds, with provenance on every call (D L6).
  - There is no first-party cost accounting, no caching, no Gemini or Groq adapter and no true offline mode (U/V A2).
- **Interviews.** `interview/engine.py` combines an immutable identity card, history, memory retrieval, identity-drift detection and contradiction detection (V A3).
- **Research.** A staged pipeline: planner → query generator → search provider → chunker → claim extractor → vector search → report service. There is no graph executor and no tool loop (V A4).
- **Memory.** Scoped by owner, persona and source, with content-hash dedupe. Score = 0.6·cos + 0.25·recency (48 h half-life) + 0.15·importance. pgvector 384-dim, but the **default embedding is a hash**. Reflections are wrapped as untrusted (V A5, D L7).
- **Jobs.** In-process asyncio with DB leases, heartbeat, recovery, cancel and idempotency (V A6).
- **Behavioral simulation.** One LLM call per persona, then aggregation. Not Monte Carlo, and not reproducible (V M9).
- **Segmentation.** Categorical groups or 2–6 quantile bands with heuristic confidence. Not learned clustering (V M8).
- **Auth.** PBKDF2, JWT, rotating refresh-session families, OTP keyed digests (15 min, 5 tries), CSRF/Origin checks, optional Neon Auth sync (V P4).
- **Ownership.** User-scoped, no organizations. IDOR tests exist (`test_*_idor.py`, `db/test_owner_id_enforcement.py`) (V P3).

## 2. Does the legacy ML beat simpler alternatives? No.

The test set is 539 held-out synthetic queries, scored on cross-view identity retrieval (`ml_persona/EXPERIMENTS.md`; V M4).

| Method | MRR | Recall@1 |
|---|---|---|
| **Lexical TF-IDF baseline** | **0.7516** | **0.6605** |
| TF-IDF+NMF blend (shipped) | 0.4327 | 0.3414 |
| Random | 0.0127 | 0.0019 |
| Occupation-frequency | 0.0119 | 0.0019 |

Conclusions:

1. The shipped NMF blend **underperforms** the plain lexical baseline by about 0.32 MRR.
2. The metric measures *identity retrieval* (whether the query view finds the same persona's other view). It does not measure *relevance to a business question*. No business-relevance label set exists (I).
3. There is no BM25 baseline, no dense-embedding baseline and no confidence intervals (V by absence).
4. An earlier evaluation found persona grounding of 50% and 0%, and flagged a 16-year-old "senior executive director" (V M5). That defect is why hard attribute validation exists.

**V2 decision:** the lexical selector is the default. NMF is kept only as an ablation row. Add BM25 and an optional small dense-embedding baseline, and build a new relevance-labelled set (see 05 §4 and 08 §2).

## 3. Evaluation lessons (most important)

- **L16 (V).** `business_matrix_r2/summary_analysis.md` reports "PASS 29/29", but the checks only test cross-business distinctness and the absence of boilerplate. Its own structure table shows most of the 8 businesses produced **0 findings and 0 recommendations**, and AI review scored 0–20. *The evaluation measured the wrong thing.* V2 grades outcomes: grounded findings, citation validity and actionable recommendations (08).
- **A9 (D).** The live AI audit passed 56/56 checks, yet the runs took 200.8 s and 175.0 s, AI review scored 42 and 45, and **evidence arrays were empty**.
- **M6 (V).** Provider 402/404/429 failures plus a silent Ollama fallback contaminated benchmark results (`business_matrix_r1_contaminated.log`). V2 records provider/model per call, and any run that falls back is marked so it is excluded from model comparisons.
- **A7/A8/L14 (D).**
  - Free aggregators averaged 51–73 s per interview turn; Freellmpool averaged 56.3 s; local Ollama 3B averaged 4.8 s.
  - The cross-route agreement study used only 2 personas × 4 questions, too small to support conclusions.
- **L4 (D).** Routing replay results were withdrawn (RouterArena columns missing).

## 4. Component classification

Priority: P0 = needed for the MVP, P1 = differentiator, P2 = later.

| Component | Class | Evidence | Rationale | Preserved knowledge | V2 equivalent | Pri |
|---|---|---|---|---|---|---|
| Persona dataset pipeline (normalize/dedupe/split, seed 42) | **RETAIN (as spec)** | M1, L8 | Sound, reproducible methodology | Filters, identity-disjoint split, revision hash | `ml/` persona pipeline, regenerated in CI from a pinned HF revision (05 §4) | P0 |
| NMF topic blend | **DEFER** (ablation only) | M4 | Loses to lexical by 0.32 MRR | Experiment protocol | Ablation row in the selector eval | P2 |
| Lexical TF-IDF selector, MMR, temperature sampling, hard filters, abstention | **RETAIN + REDESIGN** | M2, M4 | Best measured method; safety rules proven necessary (M5) | Algorithm and guards | BM25/TF-IDF hybrid selector + facet filters (05 §4) | P0 |
| Model artifacts (git-ignored NPZ, exact numeric pin) | **REPLACE** | M3, L11 | Cannot run on a fresh checkout | Revision-hash idea | Deterministic build step + artifact in object storage with a manifest | P0 |
| Two persona packages (`persona`, `personas`) | **REMOVE / merge** | M7 | Duplication | OBSERVED/INFERRED/SYNTHETIC field labels | One `Persona` schema with per-field provenance (06) | P0 |
| InterviewEngine (identity card, drift, contradiction) | **REDESIGN** | A3 | Good mechanisms, but coupled to the legacy router | Identity card, drift check | Interview node + consistency checker (05) | P0 |
| Behavioral simulation (per-persona LLM + aggregate) | **REDESIGN** | M9 | Not reproducible; no uncertainty | Structured per-persona response | Synthetic Panel with independent sampling, seeds, bootstrap and sensitivity (05 §6) | P0/P1 |
| Segmentation (quantile bands, heuristic confidence) | **REPLACE** | M8 | Heuristic confidence presented as fact | Categorical facets | Facet breakdowns of panel results, without "confidence" claims | P1 |
| Research staged pipeline | **REDESIGN** | A4 | No tool loop or verification; empty evidence (A9) | Stage decomposition | Evidence agent + evidence store + verifier (05) | P0 |
| Memory (pgvector, hash embedding, scoring formula) | **REDESIGN (narrow)** | A5, L7 | Hash embedding is not semantic | Scoping, dedupe, untrusted framing | Run-scoped evidence chunks + per-persona interview memory; real embeddings (05 §7) | P0 |
| PoolRouter + Freellmpool + keyless gateways | **REMOVE** | A1, L5, A8, M6 | Unofficial aggregators; 56 s/turn; contaminated results | Failure taxonomy; provenance per call; cooldown idea | Model gateway with ≤3 official providers + local + REPLAY (05 §8) | P0 |
| Routing-research dashboards / RouterArena | **REMOVE** | L2, L4 | Not the product's value; results withdrawn | — | — | — |
| Jobs runtime (leases, heartbeat, cancel, idempotency) | **RETAIN (as spec) / REDESIGN** | A6 | Correct semantics | Lease/heartbeat/idempotency rules | Postgres `SKIP LOCKED` job table + separate worker (04 §5) | P0 |
| Auth (PBKDF2/JWT/refresh/OTP/CSRF) | **REPLACE** | P4 | Large custom attack surface for a hackathon | CSRF/Origin lessons, refresh rotation | Managed identity (Firebase Auth) with backend token verification (ADR-006) | P0 |
| Demo/judge brute-force exemption | **REMOVE** | P5, L13 | Security anti-pattern | — | Read-only seeded demo workspace with normal auth (07 §6) | P0 |
| Payments (Stripe), demo lab, diagnostics routers | **REMOVE** | P1 | Scope sprawl | — | — | — |
| Ownership checks + IDOR tests | **RETAIN (as spec)** | P3 | Validated security behavior | Test cases | Workspace-scoped authorization + IDOR contract tests (07 §6) | P0 |
| Pagination (limit/offset, inconsistent) | **REPLACE** | P2 | Inconsistent | — | Cursor pagination everywhere (06 §3) | P0 |
| SSE only for interviews; polling elsewhere | **REDESIGN** | P2 | Run progress needs a single stream | — | One run-event SSE stream with `Last-Event-ID` replay (06 §5) | P0 |
| Frontend custom navigation + mock store | **REPLACE** | P6 | Non-standard routing; bespoke mocks | Visual ideas only | TanStack Router + Query + MSW mocks generated from the contract (04 §3) | P0 |
| 36 Alembic migrations | **REPLACE** | L15 | Legacy schema is not the V2 model | Entity lessons | Fresh baseline migration from 06 | P0 |
| Golden edge-case tests | **RETAIN (as spec)** | L17, M10 | Validated regression knowledge | See §5 | Golden suite in 08 §4 | P0 |
| 8 business-matrix scenarios | **RETAIN (as seeds)** | L16 | Realistic, diverse prompts | Scenario briefs | Golden scenarios G1–G8 (08 §4) | P0 |
| Grounding datasets under NC/academic licenses (personahub CC-BY-NC-SA, empathetic_dialogues CC-BY-NC, UCSD Amazon) | **REMOVE** | L9 | License-incompatible with a public demo or commercial use | — | Only CC-BY/permissive sources, with attribution (06 §8) | P0 |
| Deployment lessons | **RETAIN** | P8 | Hard-won fixes | Migrations from the release image; hosted /docs disabled; exact CORS origins; rate limits | 07 | P0 |
| Engineering principles (RULES.md) | **RETAIN** | L12 | Directly support reliability | Explicit failure; provenance; adapter boundary; legitimate free-tier use; labelled demo cache; one AI system shown to users | 02 ADR list, 05 §8 | P0 |
| Docs sprawl (SUMMARY 103 KB etc.) | **REMOVE** | L15 | Unmaintainable | — | These 14 files + ADRs | — |

## 5. Regression knowledge to carry forward

These come from `apps/backend/tests/api/test_business_matrix_edge_fixes.py` (V L17, M10) and become golden cases E1–E10 in 08 §4:

1. Refuse a study defined only by a title (no decision question).
2. Refuse to generate a report when there is no data.
3. Refuse a report when the personas produced no findings. Never pad.
4. Strip report sections that have no grounding.
5. Reject out-of-range or duplicate persona-role counts.
6. Role and entity IDs are server-owned. Client-supplied IDs are ignored.
7. Strip HTML from titles and text inputs.
8. AI review or verification requires a primary artifact.
9. Every citation must resolve to a stored source chunk. Unsupported claims are downgraded, not hidden.
10. Invalid LLM structured output fails explicitly; it is never silently coerced.

Also carry forward:
- Impossible persona attributes must be rejected, e.g. the 16-year-old executive (M5).
- Contaminated runs (provider fallback mid-run) must be flagged (M6).

## 6. Legal / reuse notes

- **Nemotron-Personas datasets** are CC-BY-4.0. Attribution and a modification notice are required. Narratives may contain sensitive attributes, and the data has no income or OCEAN fields (D M11). V2 does not impute either.
- No legacy source is copied into V2. Only specifications, algorithms (re-implemented), scenario briefs and test intentions carry over. If the target hackathon requires a new project, disclose this in the submission (02 ADR-001).

# 11 · 24-hour execution and work distribution

Started 14 Dec 2026 (T+0 = this commit). Audited against `origin/main` at `07fe18b`, every remote branch, the code, the test suites and `evals/reports`. The trackers (Pantha's implementation tracker, the team files) were older than the code in places; the code wins here.

**Scope rule (14 Dec):** nothing is deferred or optional. The full 09 roadmap, the 09 stretch tasks and every 10 §10 extension task are in scope. Sections A and B are generated from one table so counts stay consistent.

## How to use this file (people and coding agents)

This is the team's single source of truth for who does what. **Every teammate and every coding agent working on BebshaX reads this file before starting and updates it after finishing.**

1. **Pick work from your own section in C** ("Start now" first). To take someone else's task, add a line to G first and tell the owner; never edit a module another person is actively changing.
2. **Before coding:** `git pull`, read the task's row in B (dependencies, remaining work), and check G for recent changes to the same area.
3. **Status words in B mean exactly this** (F, definition of done): Not started → Partial → Implemented → Unit/integration-tested → Standalone/LIVE-tested → Production-integrated → Deployed → Human reviewed → Accepted. Only a named reviewer's sign-off makes a task *Accepted*. Never mark more than the evidence shows; fixture or FAKE tests are not production readiness.
4. **After a milestone:** run the relevant tests, commit, push, then (a) update the task's row in B, (b) add a row at the top of G with the commit SHA and the evidence path, (c) fix the counts in A if a status changed.
5. **Never:** commit `.env` or keys; fabricate human reviews or evaluation numbers; force-push; drop a task from scope (nothing is optional, 14 Dec decision).
6. **Paid model calls are on hold** (OpenAI credit nearly used up, 14 Dec). Build and test in FAKE mode; list any LIVE run you need in G as "pending, paid" with a cost estimate.
7. **Local services for extension tests:** Neo4j 5.26 (`NEO4J_URI`, tests skip without it) and a Postgres `*_test` database (`DATABASE_URL`). See `docs/` and the test docstrings.

### Next actions by person (updated 14 Dec, after T+7)

| Person | Do next (in order) | Waiting on |
|---|---|---|
| Samprity | ~~BE-07 resolve_citation~~, ~~Insights API pages~~, ~~projection job~~, ~~AX-BE-06 flags~~ (done); ~~EV-03 A1/Full−Critic (FAKE)~~ (done); ~~AX-INF-05 ledger~~ (done, keep rows current); ~~AX-AI-06~~ (done; video pending); EV-03 LIVE arms when budget allows; EV-03 A1 + Full−Critic built in FAKE (~3 h); EV-02 + EV-03 human sheets; SUB-02 video | Pantha OK for handlers in `api/`; LIVE budget for EV-03 runs |
| Pantha | BE-07 PublishGate — call `enqueue_projection(session, ws, run_id, version)` in the publish transaction (unblocks graph/lakehouse, FE-06, replay); ML-01 → ML-02 persona pack + selector; mount `/mcp` in the API; review AI-04–AI-09, ML-04/05 | — |
| Sazid | Switch run worker to real tools (`PostgresEvidenceSearch` + `graph_assisted`, `PanelStatsTools`); Neo4j + Delta on staging behind flags (AX-INF-01); outbox consumer (AX-INF-02); drop "more diverse panel" from the dossier (EV-03) | BE-07 for real publishing |
| Tayeb | Merge `tayeb/frontend` to main; real API for auth/studies/runs/SSE; AX-FE-01/02 against the new Insights contract paths; remove any "more diverse panel" copy | BE-07 for the brief view |

## A. Executive progress summary

| Measure | Count |
|---|---:|
| Total tasks (09 roadmap incl. stretch + 10 extension, de-duplicated) | 93 |
| Formally accepted (reviewer sign-off recorded) | 0 |
| Implemented, awaiting review or validation | 36 |
| Standalone LIVE-tested (agents) | 9 |
| Production-integrated (runs in the product worker with real services) | 0 |
| Deployed (staging, FAKE/health only) | 1 |
| Partially implemented | 28 |
| Not started | 29 |
| Blocked by an unbuilt dependency (of the unfinished) | 24 |
| Need human work (reviews, video, conversations, organizer contact) | 7 |
| Estimated remaining engineering + human hours | ~196 h |

Implementation is not acceptance. **No task is formally accepted:** no reviewer sign-off is recorded anywhere. **No task is production-integrated:** the Run worker (`jobs/run_common.py`) still builds FAKE tools, so every LIVE agent result is standalone.

Reconciliation notes:

- **Counts.** 09 lists 72 tasks including AX-INF-00, AX-BE-06, AX-FE-03 and AX-AI-04. 10 §10 adds 21 more. The union is 93.
- **Owners.** 09 and 10 disagree on AX-INF-00, AX-BE-06, AX-FE-03 and AX-AI-04. Both are shown as "Original Owner"; "Updated Owner" is this plan's assignment.
- **Effort.** 09's estimates are kept for untouched tasks; "Estimated Hours" is the remaining work, not the original estimate.

## B. Complete task inventory

| Task ID | Description | Original Owner | Updated Owner | Implementation Status | Validation Status | Dependencies | Remaining Work | Estimated Hours | Priority | Target Completion |
|---|---|---|---|---|---|---|---|---:|---|---|
| C-00 | Organizer facts (shortlist, track, slot, venue) | Sazid | Sazid | Partial | None | — | Record organizer answers with source+date | 1 | P0 | T+2 |
| C-01 | OpenAPI contract | Pantha | Pantha | Implemented | Awaiting review | C-00 | Reviewer sign-off (Tayeb, Samprity) | 0 | P0 | T+2 |
| C-02 | Event/agent schemas + fixtures | Samprity | Samprity | Implemented | Awaiting review | C-00 | Pantha sign-off on tool signatures | 0 | P0 | T+2 |
| INF-01 | Repo, CODEOWNERS, protected main | Sazid | Sazid | Implemented | Awaiting review | C-00 | Confirm branch protection | 0.5 | P0 | T+4 |
| INF-02 | CI checks | Sazid | Sazid | Implemented | Awaiting review | INF-01 | Show a failing check blocks merge | 0.5 | P0 | T+4 |
| INF-03 | Contract drift CI | Sazid | Sazid | Implemented | Awaiting review | C-01, C-02 | Deliberate-drift proof | 0.5 | P0 | T+4 |
| INF-04 | Local stack (make up) | Sazid | Sazid | Implemented | Awaiting review | INF-01 | Clean-machine timing | 0.5 | P0 | T+4 |
| INF-05 | Postgres job queue + worker | Sazid | Sazid | Implemented | Unit/integration-tested | BE-01 | Review sign-off | 0 | P0 | T+4 |
| INF-06 | Staging deploy pipeline | Sazid | Sazid | Partial | Deployed (partial) | INF-02, INF-04 | Deploy API+worker with real tools; smoke ≤15 min | 4 | P0 | T+12 |
| INF-07 | Tracing (one run = one trace) | Sazid | Sazid | Not started | None | INF-06 | obs/ has health only; add node+model spans | 4 | P0 | T+14 |
| INF-08 | Walking-skeleton E2E on every merge | Sazid | Sazid | Partial | Unit/integration-tested | INF-06, BE-05, AI-03, FE-04 | Suites exist in e2e/; wire to staging + FE | 3 | P0 | T+16 |
| INF-09 | REPLAY engine | Sazid | Sazid | Partial | Unit/integration-tested | BE-05, BE-07 | demo/replay.py exists; event-identical check on a real recorded run | 2 | P0 | T+16 |
| INF-10 | Rollback ≤ 5 min, prod smoke | Sazid | Sazid | Not started | None | INF-07, EV-07 | Rehearse rollback | 3 | P0 | T+20 |
| INF-11 | Venue laptop LOCAL (Ollama) fallback | Sazid | Sazid | Not started | None | INF-04, INF-09, AI-02 | First Ollama run ever; demo study offline | 4 | P0 | T+18 |
| BE-01 | Database foundation | Pantha | Pantha | Implemented | Unit/integration-tested | C-01, INF-04 | Reviewer sign-off | 0 | P0 | T+4 |
| BE-02 | Auth + workspace access | Pantha | Pantha | Implemented | Unit/integration-tested | BE-01 | Reviewer sign-off | 0 | P0 | T+4 |
| BE-03 | Study + source APIs | Pantha | Pantha | Implemented | Unit/integration-tested | BE-02 | Reviewer sign-off | 0 | P0 | T+4 |
| BE-04 | Run lifecycle | Pantha | Pantha | Implemented | Unit/integration-tested | BE-01, INF-05 | Reviewer sign-off | 0 | P0 | T+4 |
| BE-05 | SSE event stream | Pantha | Pantha | Implemented | Unit/integration-tested | BE-04, C-02 | Reviewer sign-off | 0 | P0 | T+4 |
| BE-06 | Evidence ingestion + hybrid search | Pantha | Pantha | Partial | Unit/integration-tested | BE-01, AI-02 | LIVE 768-d embedding check; hybrid > FTS on 20 labelled queries; staging activation | 3 | P0 | T+10 |
| BE-07 | Citation resolution + PublishGate + export | Pantha | Samprity (resolve_citation) + Pantha (PublishGate, export) | Partial | Unit/integration-tested | BE-04, C-02 | resolve_citation DONE 2459f88 (Postgres; CHUNK with run eligibility + quote check, PANEL_STAT, RESPONSE; other workspace/run → NOT_FOUND; Critic catches a planted fake citation on real Postgres). Still: Pantha PublishGate writing Brief/Claim/Citation rows, export; worker registry swap (Sazid) | 3 | P0 | T+8 |
| BE-08 | Interview API | Pantha | Pantha | Not started | None | BE-04, C-01, AI-10 | 409 on unpublished run; turn rate limit | 4 | P1 | T+16 |
| ML-01 | Persona pack build (Nemotron, pinned) | Pantha | Pantha | Not started | None | INF-04 | Hash-identical rebuild; E14 = 0 | 8 | P0 | T+8 |
| ML-06 | bn_in_proxy pack + labels | Pantha | Pantha | Not started | None | ML-01 | region_label on 100%; CC-BY manifest | 6 | P0 | T+10 |
| ML-02 | Persona selector (TF-IDF+BM25 RRF) | Pantha | Pantha | Not started | None | ML-01 | Deterministic; abstains, no padding | 8 | P0 | T+12 |
| ML-03 | Selector eval (120 items, κ, nDCG@10) | Pantha | Pantha (+Samprity labels) | Not started | Needs human work | ML-02, ML-06 | Relevance set + double labels | 8 | P0 | T+18 |
| ML-04 | Deterministic statistics | Pantha | Samprity | Implemented | Unit/integration-tested | C-02 | Implemented a5a4a8c; worker registry swap (with Sazid); Pantha review | 1 | P0 | T+10 |
| ML-05 | Robustness scoring | Pantha | Samprity | Implemented | Unit/integration-tested | ML-04 | Implemented 2263a92, 10/10 planted cases; AI-09 LIVE re-run on it; review | 1 | P1 | T+13 |
| ML-07 | Retrieval eval (40 queries) | Pantha | Samprity | Partial | Controlled run | BE-06 | ca44b88: FTS 0.25, hybrid 0.50 (controlled embeddings), graph +0.00 on BE-06 20 queries. Still: 20 human labels over G1–G8, contextual-headers arm (not built), LIVE embeddings (paid, on hold) | 3 | P1 | T+18 |
| AI-01 | LangGraph spike | Samprity | Samprity | Implemented | Awaiting review | C-00 | Sazid sign-off on memo | 0 | P0 | T+4 |
| AI-02 | Model gateway | Samprity | Samprity | Implemented | Unit/integration-tested | AI-01 | Pantha sign-off | 0 | P0 | T+4 |
| AI-03 | Walking skeleton in worker | Samprity | Samprity | Implemented | Unit/integration-tested | AI-01, AI-02, C-02, BE-01 | FAKE run PUBLISHED on staging (needs INF-06 + BE-07) | 1 | P0 | T+12 |
| AI-04 | Guard + planner + approval | Samprity | Samprity | Implemented | Standalone LIVE-tested | AI-03 | Routing fix done + LIVE re-gated (86d850b); human rubric; Pantha review | 0.5 | P0 | T+3 |
| AI-05 | Evidence Analyst | Samprity | Samprity | Implemented | Standalone LIVE-tested | AI-03, BE-06 | Worker activation of real search; human citation audit | 1 | P0 | T+12 |
| AI-06 | Persona panel + SelectPanel | Samprity | Samprity | Implemented | Standalone LIVE-tested | AI-03, ML-02 | Wire ML-02 when it lands | 1 | P0 | T+14 |
| AI-07 | Critic / verifier | Samprity | Samprity | Implemented | Standalone LIVE-tested | AI-05, AI-06, ML-04 | Real resolve_citation + ML-04; κ | 1 | P0 | T+12 |
| AI-08 | Synthesizer + PublishGate | Samprity | Samprity | Implemented | Standalone LIVE-tested | AI-07, BE-07 | Wire real PublishGate; LIVE run in product | 1 | P0 | T+14 |
| AI-09 | Robustness sweep | Samprity | Samprity | Implemented | Standalone LIVE-tested | AI-06, ML-05 | Re-run on ML-05 | 0.5 | P1 | T+15 |
| AI-10 | Interview node (identity, memory, drift) | Samprity | Samprity | Implemented | Standalone LIVE-tested | AI-06 | Done: recall 10/10, FPR 0/10 scripted; LIVE 6 interviews. Needs BE-08 API + FE-09; human transcript review | 1 | P1 | T+12 |
| AI-11 | Bounded replan | Samprity | Samprity | Implemented | Standalone LIVE-tested | AI-07 | Sazid review | 0 | P1 | T+15 |
| AI-12 | Web search → stored sources | Samprity | Samprity | Not started | None | BE-06, C-00 (provider+key) | Search provider adapter via the SSRF fetcher; URL+retrieval time | 5 | P1 | T+16 |
| AI-13 | Read-only MCP server | Samprity | Samprity | Implemented | Standalone LIVE-tested | AI-08, BE-02 | Mount /mcp in API; deploy | 1 | P1 | T+14 |
| FE-01 | App on MSW mocks | Tayeb | Tayeb | Implemented | Unit/integration-tested | C-01, C-02 | Merge tayeb/frontend into main | 1 | P0 | T+3 |
| FE-02 | Auth + DEMO read-only | Tayeb | Tayeb | Partial | Unit/integration-tested | FE-01 | Real Firebase auth against API | 2 | P0 | T+8 |
| FE-03 | Study/source forms | Tayeb | Tayeb | Partial | Unit/integration-tested | FE-02, C-01 | Real API | 2 | P0 | T+10 |
| FE-04 | Run progress (SSE) | Tayeb | Tayeb | Partial | Unit/integration-tested | FE-01, C-02 | Real SSE | 3 | P0 | T+10 |
| FE-05 | Plan approval/edit | Tayeb | Tayeb | Partial | Unit/integration-tested | FE-04 | Real approve endpoint | 2 | P0 | T+11 |
| FE-06 | Brief view + citations + labels | Tayeb | Tayeb | Partial | Unit/integration-tested | FE-04, BE-07 | Real brief read (needs BE-07 read) | 3 | P0 | T+14 |
| FE-07 | Accessibility + mobile E2E | Tayeb | Tayeb | Partial | Unit/integration-tested | FE-03..06 | Re-run on live data | 1 | P0 | T+18 |
| FE-08 | Claim → exact span | Tayeb | Tayeb | Partial | Unit/integration-tested | FE-06 | Real chunk endpoint | 1 | P1 | T+15 |
| FE-09 | Interview UI | Tayeb | Tayeb | Not started | None | FE-06, BE-08 | Chat UI with SYNTHETIC label + drift flag | 6 | P1 | T+18 |
| FE-10 | Robustness view | Tayeb | Tayeb | Partial | Unit/integration-tested | FE-06 | Real verdicts | 1 | P1 | T+15 |
| FE-11 | Frontend CI | Tayeb | Tayeb | Implemented | Unit/integration-tested | FE-07 | Runs on main after merge | 0.5 | P0 | T+4 |
| FE-12 | i18n catalog en/bn | Tayeb | Tayeb | Implemented | Unit/integration-tested | FE-01 | 360 px bn check on live data | 0.5 | P0 | T+18 |
| FE-13 | Frontend cleanup/perf | Tayeb | Tayeb | Partial | Unit/integration-tested | FE-07, FE-11 | Before/after metrics on main | 2 | P1 | T+20 |
| EV-01 | Eval harness in CI | Sazid | Sazid | Partial | Unit/integration-tested | INF-08 | evals.yml exists; CI-generated report with SHA | 1 | P0 | T+16 |
| EV-02 | AI evals (08 §3) | Samprity | Samprity | Partial | Needs human work | EV-01, AI-08 | Judge for persona fidelity, consistency, planted sensitivity, re-run variance; human sheets | 6 | P0 | T+18 |
| EV-03 | Ablation B0 / A1 / Full / Full−Critic | Samprity | Samprity | Partial | LIVE (automated metrics) | EV-02 | B0 vs Full LIVE done (G1–G8). A1 single-agent and Full − Critic arms built 822a226 and smoke-run in FAKE (all 4 arms complete; not results). Still: 16 LIVE runs for A1 + Full − Critic (~$10–15, on hold: no budget), repeat runs, human fabricated-claim audit | 3 | P1 | T+18 |
| EV-04 | Edge cases E1–E18 in CI | Sazid | Sazid | Partial | Unit/integration-tested | BE-07, AI-08 | e2e/edge exists; needs BE-07 | 2 | P0 | T+18 |
| EV-05 | Load/latency | Sazid | Sazid | Partial | None | INF-06, AI-08 | Run on staging, record cost per run | 2 | P0 | T+19 |
| EV-06 | Chaos / no duplicate model_call | Sazid | Sazid | Partial | Unit/integration-tested | AI-02, INF-05, INF-06 | Run on staging | 1 | P0 | T+19 |
| EV-07 | Security suite (IDOR, SSRF, MCP) | Sazid | Sazid | Partial | Unit/integration-tested | BE-03, BE-06, INF-06 | Run on staging incl. /mcp | 2 | P0 | T+19 |
| DM-01 | Rehearsals ≥ 95% success | Sazid | Sazid | Not started | None | INF-09..11, EV-05 | ≥ 20 runs (scheduled 23–25 Dec, outside 24 h) | 8 | P0 | after T+24 |
| DM-02 | About content | Tayeb | Tayeb | Partial | Unit/integration-tested | FE-07, FE-12 | Review vs BR-1/14/15 | 1 | P0 | T+18 |
| DM-03 | Method & results page | Samprity | Samprity | Implemented | Awaiting review | EV-02 | Refresh numbers as EV-02 fills | 0.5 | P0 | T+22 |
| SUB-01 | Submission dossier | Sazid | Sazid | Partial | None | C-00, SUB-02 | Apply claims review; submit | 1 | P0 | T+0 (14 Dec 23:59) |
| SUB-02 | Submission video | Samprity | Samprity (human) | Not started | Needs human work | C-02, FE-01 | Voiceover brief and shot list ready (a2ed143): `docs/submission/voiceover-brief.md`. Still: record ≤ 3:01; Sazid sign-off | 3 | P0 | T+0 (14 Dec 23:59) |
| BIZ-01 | Founder conversations | Tayeb | Tayeb (human) | Not started | Needs human work | C-00 | 3–5 real conversations, dated log | 4 | P0 | T+24 |
| AX-INF-00 | Organizer scoring/eligibility confirmation | Sazid / Samprity | Samprity (human contact) | Not started | Needs human work | C-00 | Ask organizers; record dated answer | 1 | P1 | T+2 |
| AX-BE-01 | Extension contracts: DTOs, outbox, projection status | Tayeb | Samprity | Implemented | Unit/integration-tested | C-01, BE-01 | Contracts done (2a503f5–ab32502); API handlers done (e0b8438): GET runs/{id}/genome, runs/{id}/snapshot, studies/{id}/history, studies/{id}/compare. Still: projection job that fills graph + lakehouse from real runs (AX-INF-02), review | 0 | P1 | T+5 |
| AX-AI-01 | Event/tool schema extensions | Pantha | Samprity | Implemented | Unit/integration-tested | C-02, AX-BE-01 | Done 03eb701 (retrieval provenance fields, MCP input schemas). Review | 0 | P1 | T+5 |
| AX-INF-01 | Neo4j + Delta deployment spike | Pantha | Sazid | Partial | Unit/integration-tested | INF-04, INF-06 | Local Neo4j 5.26.19 + Java 21 + local Delta proven; still: compose profile, staging Neo4j (Aura/Render), GCS for Delta, flags in deploy | 3 | P1 | T+6 |
| AX-BE-02 | Neo4j repository + projections | Samprity | Samprity | Partial | Unit/integration-tested | AX-BE-01, BE-06, BE-07, AX-INF-01 | Repository done + tested on real Neo4j (43fc8e3); needs projection job from Postgres (AX-INF-02), Hypothesis/Theme nodes, real BE-07 claims | 2 | P1 | T+11 |
| AX-BE-03 | Graph candidate retrieval + RRF + ablation | Samprity | Samprity | Implemented | Unit/integration-tested | AX-BE-02, ML-07 | Done eae2ac5 on real Postgres+Neo4j; ML-07 shows no recall gain yet (no published claims). Needs projection job + worker wiring | 1 | P1 | T+14 |
| AX-AI-02 | Graph-assisted search in Evidence Analyst | Pantha | Samprity | Implemented | Unit/integration-tested | AI-05, AX-BE-03 | Done eae2ac5 (`graph_assisted` wrapper, GRAPH/FUSED provenance reaches Evidence Analyst). Worker wiring (Sazid) + review | 1 | P1 | T+15 |
| AX-BE-04 | Delta Bronze/Silver/Gold + DuckDB reads | Sazid | Samprity | Implemented | Unit-tested (local Delta) | AX-BE-01, ML-04, AX-INF-01 | Done 757d7f5: schema refusal, DuckDB analytics, retention, provenance. Still: API endpoints, projection job, GCS storage | 3 | P1 | T+15 |
| AX-INF-02 | Projection jobs, telemetry, failure recovery | Pantha | Samprity (job) + Sazid (deploy) | Implemented | Unit/integration-tested | INF-05, AX-BE-01/02/04 | Done 848b0fa: `domain/projection` (outbox enqueue, Postgres record builder, drain worker with SKIP LOCKED, retry cap → ERROR code, newer version → STALE, store off → stays PENDING, unpublished → NOT_PUBLISHED) + `projection.drain` job kind. Still: PublishGate must call `enqueue_projection` in its transaction (Pantha); a schedule/trigger for the job and staging stores (Sazid); telemetry | 2 | P1 | T+16 |
| AX-AI-03 | MCP Genome + Analytics tools | Pantha | Samprity | Implemented | Unit/integration-tested | AI-13, AX-BE-02/04 | Done 373fe61 (4 read-only MCP tools, stranger → Not found). Still: recorded client transcript; /mcp mount in API | 1 | P1 | T+17 |
| AX-AI-05 | Verification MCP interface | Pantha | Samprity | Implemented | Unit/integration-tested | AX-AI-03 | Done 373fe61 (`check_claim_support`). Review | 0 | P2 | T+18 |
| AX-AI-04 | Cross-model robustness comparison | Samprity / Sazid | Samprity | Not started | None | AI-02, AI-09, EV-02 | Second model family; per-provider logs; report | 4 | P2 | T+19 |
| AX-BE-05 | Extra extraction methods (tables, browser) | Sazid | Sazid | Not started | None | BE-06 | Method fixtures + SSRF regressions | 4 | P2 | T+16 |
| AX-BE-06 | Simulation quality flags | Pantha / Samprity | Samprity | Implemented | Unit-tested | ML-04, ML-05 | Done c74f31a: `ml/quality.py` — duplicates/near-duplicates, invalid rate (>20%), persona attributes outside study facets, homogeneity (≥90%, n≥8); contract `$defs/quality_flag`. Planted cases flagged, clean fixture unflagged and unmodified. A FAKE panel raises 1,587 duplicate pairs (templated fake answers, expected). Still: compute on real runs and expose to the brief/snapshot (with PublishGate/worker), AX-FE-03 UI (Tayeb), review | 1 | P2 | T+14 |
| AX-BE-07 | Watchlist source-check endpoint | Sazid | Sazid | Not started | None | BE-03, BE-06 | Opt-in/out, auth, rate limit, changed hash | 2 | P2 | T+14 |
| AX-INF-03 | n8n watchlist workflow | Pantha | Sazid | Not started | None | AX-BE-07 | Changed-source workflow, credential isolation | 3 | P2 | T+17 |
| AX-FE-01 | Customer Genome Explorer (D3) | Pantha | Tayeb | Not started | None | FE-06, AX-BE-01 | Mock + live graph, provenance, a11y fallback | 6 | P1 | T+17 |
| AX-FE-02 | Research history + snapshot compare | Pantha | Tayeb | Not started | None | FE-06, AX-BE-01 | Two real snapshots compared | 4 | P1 | T+17 |
| AX-FE-03 | Source metadata + quality warnings UI | Tayeb / Samprity | Tayeb | Not started | None | AX-BE-05/06, FE-06 | en/bn warnings, no validity claim | 2 | P2 | T+17 |
| AX-FE-04 | Watchlist UI | Sazid | Tayeb | Not started | None | AX-BE-07, AX-INF-03 | User controls subscription | 2 | P2 | T+18 |
| AX-FE-05 | Provenance log + founder feedback | Sazid | Tayeb | Not started | Needs human work | BIZ-01, AX-FE-01/02 | Linked artifacts; real feedback | 2 | P2 | T+20 |
| AX-INF-04 | Cross-system E2E/security (graph/lake/MCP) | Tayeb | Sazid | Not started | None | AX-FE-01/02, AX-AI-03 | IDOR, deletes, labels, replay, offline | 4 | P1 | T+20 |
| AX-INF-05 | Score evidence ledger + dossier + demo proof | Samprity | Samprity | Partial | Checked by script | AX-INF-00, AX-INF-04 | Ledger ec6ae17: `docs/submission/evidence-ledger.md` (24 capabilities + 4 eval results: owner, highest level reached, commit, code, test/report, what is not yet true, never-claim list) + `check_ledger.py` (paths exist, commits exist, commit = last change of the file). Still: rubric field + eligibility (AX-INF-00 answers), demo timestamps (SUB-02 video), dossier update from the ledger, update rows as integration lands | 1 | P1 | T+22 |
| AX-INF-06 | Grafana on real telemetry | Samprity | Sazid | Not started | None | INF-07, AX-INF-02 | Real metrics only | 1 | P2 | T+20 |
| AX-AI-06 | Method page + video evidence for additions | Sazid | Samprity | Partial | Checked by script | AX-AI-02/03, SUB-02 | Done 1efdd90: method page "Additions" table with status labels + EV-03 and ML-07 results (diversity claim withdrawn); `docs/submission/demo-labels.md` captions (EN + BN) per feature; checker fails on overclaiming wording. Still: native-speaker check of Bangla captions; record the video (SUB-02) and write timestamps into the ledger | 1 | P1 | T+22 |

## C. Individual work distribution

Capacity assumption: four people × ~16 focused hours = **~64 person-hours**, plus Samprity's coding agent. Remaining work is **~245 h**. The gap is ~180 h unless the agent sustains several times a human's throughput on well-specified tasks. Section D shows what must land first so the core product works even if the extension does not finish.

### Samprity (AI, statistics, extension acceleration) — ~100 h assigned, agent-assisted

1. **Completed:** C-02, AI-01–AI-09, AI-11, AI-13 (implemented + standalone LIVE where applicable), DM-03, EV-02 automated report, SUB-01 claims review + evidence summary.
2. **Partial:** EV-02 (human sheets + 4 automated metrics open), AI-05/AI-07/AI-08 integration seams.
3. **Remaining:** classifier routing (AI-04), ML-04, ML-05, ML-07, BE-07 `resolve_citation`, AI-10, AI-12, EV-03, AX-BE-01, AX-AI-01, AX-BE-02/03/04, AX-AI-02/03/04/05, AX-BE-06, AX-INF-00 (contact), AX-INF-05, AX-AI-06, SUB-02 video, ML-03 labels.
4. **Start now:** graph/lakehouse API handlers + projection job; EV-03 A1/Full−Critic (FAKE); human eval sheets. *(Done since T+0: AI-04 routing, ML-04, ML-05, AI-10, AX-BE-01/02/03/04, AX-AI-01/02/03/05, ML-07 controlled run, EV-03 B0 vs Full.)*
5. **Blocked:** AX-BE-02 (needs AX-INF-01 Neo4j), AX-BE-04 (needs AX-INF-01 Delta), AI-12 (needs a search provider + key decision), ML-03 labels (needs ML-02).
6. **Transferred in:** ML-04, ML-05, ML-07, `resolve_citation` half of BE-07 (from Pantha); AX-BE-01 (from Tayeb); AX-AI-01/02/03/05 (from Pantha); AX-BE-04 (from Sazid); AX-AI-06 (from Sazid).
7. **Workload:** ~100 h.
8. **24 h deliverables:** routing fix re-gated; ML-04 + ML-05 merged with property tests; AI-10 node with drift metrics; extension contracts; Neo4j/Delta repositories with integration tests (if AX-INF-01 lands); EV-03 automated arms.

### Pantha (production backend critical path) — ~37 h

1. **Completed:** C-01, BE-01–BE-05, BE-06 (FTS + hybrid code).
2. **Partial:** BE-06 (LIVE embedding + hybrid > FTS report), BE-07 (not started on any branch).
3. **Remaining:** BE-07 PublishGate + export, ML-01, ML-06, ML-02, ML-03, BE-08.
4. **Start now:** BE-07 PublishGate, ML-01.
5. **Blocked:** ML-02 → ML-01; ML-03 → ML-02 + ML-06; BE-08 → AI-10 contract.
6. **Transferred out:** ML-04/05/07, BE-07 `resolve_citation`, AX-AI-01/02/03/05, AX-FE-01/02, AX-INF-01/02/03.
7. **Workload:** ~37 h — still over 16 h, so ML-06 is the next candidate to move if ML-01 runs late.
8. **24 h deliverables:** PublishGate writing Brief/Claim/Citation rows; persona pack + selector behind the `select_personas` contract.

### Sazid (infrastructure and production execution) — ~62 h

1. **Completed:** INF-01–INF-05, staging (Render + Neon), CI, REPLAY engine, e2e suites, SUB-01 dossier draft.
2. **Partial:** INF-06 (FAKE/health only), INF-08, INF-09, EV-01, EV-04–EV-07, SUB-01.
3. **Remaining:** SUB-01 submit tonight; worker real-tool activation; AX-INF-01 Neo4j + Delta compose/staging; AX-INF-02 projection jobs; AX-INF-03 n8n; AX-BE-05, AX-BE-07; INF-07 tracing; INF-10/11; AX-INF-04, AX-INF-06; EV-04–EV-07 on staging.
4. **Start now:** SUB-01, worker activation of `PostgresEvidenceSearch`, AX-INF-01.
5. **Blocked:** INF-09 real recording (needs BE-07), EV-04 (BE-07), AX-INF-02 (AX-BE-02/04).
6. **Transferred in:** AX-INF-01/02/03 (from Pantha), AX-INF-04 (from Tayeb), AX-INF-06 (from Samprity).
7. **Workload:** ~62 h.
8. **24 h deliverables:** submission sent; worker runs LIVE with real search; Neo4j + Delta available locally and on staging behind flags; tracing.

### Tayeb (complete frontend) — ~46 h

1. **Completed:** FE-01 and FE-11/FE-12 on `tayeb/frontend` (37 commits, not on main); most FE screens against MSW mocks.
2. **Partial:** FE-02–FE-08, FE-10, FE-13, DM-02.
3. **Remaining:** merge to main; real API for auth, studies, runs, SSE, approval, brief; FE-09 interview UI; AX-FE-01–05; BIZ-01.
4. **Start now:** merge `tayeb/frontend`; real auth + study + run APIs (all exist on main).
5. **Blocked:** FE-06 brief read (BE-07), FE-09 (BE-08), AX-FE-01/02 live data (AX-BE-02/04), AX-FE-03 (AX-BE-06), AX-FE-04 (AX-BE-07).
6. **Transferred in:** AX-FE-01/02 (from Pantha), AX-FE-04/05 (from Sazid). Transferred out: AX-BE-01, AX-INF-04.
7. **Workload:** ~46 h.
8. **24 h deliverables:** frontend on main talking to the real API end to end; graph explorer and history screens on contract mocks.

## D. Dependency and critical-path analysis

```mermaid
graph LR
  ML01[ML-01 pack] --> ML06[ML-06 bn proxy] --> ML02[ML-02 selector] --> AI06i[AI-06 real panel]
  ML04[ML-04 stats] --> AI07i[AI-07 real stats]
  ML04 --> ML05[ML-05 robustness] --> AI09i[AI-09 real sweep]
  BE07[BE-07 resolve + PublishGate] --> AI08i[AI-08 real publish]
  W[Worker real tools] --> E2E((LIVE Bangla run in product))
  AI06i --> E2E
  AI07i --> E2E
  AI08i --> E2E
  FEM[FE merge + real API] --> E2E
  E2E --> DEP[Staging deploy] --> EV[EV-04..07 on staging] --> DM01[DM-01 rehearsals]
  AXBE01[AX-BE-01 contracts] --> AXAI01[AX-AI-01 schemas]
  AXINF01[AX-INF-01 Neo4j+Delta] --> AXBE02[AX-BE-02 graph repo] --> AXBE03[AX-BE-03 Graph RAG] --> AXAI02[AX-AI-02 analyst uses graph]
  BE07 --> AXBE02
  AXINF01 --> AXBE04[AX-BE-04 lakehouse]
  ML04 --> AXBE04
  AXBE02 --> AXAI03[AX-AI-03 MCP genome/analytics]
  AXBE04 --> AXAI03 --> AXAI05[AX-AI-05 verify MCP]
  AXBE02 --> AXINF02[AX-INF-02 projection jobs]
  AXBE04 --> AXINF02
  AXBE01 --> AXFE01[AX-FE-01 genome UI]
  AXBE01 --> AXFE02[AX-FE-02 history UI]
  ML05 --> AXBE06[AX-BE-06 quality flags] --> AXFE03[AX-FE-03 warnings UI]
  AXBE07[AX-BE-07 watchlist API] --> AXINF03[AX-INF-03 n8n] --> AXFE04[AX-FE-04 watchlist UI]
  AXFE01 --> AXINF04[AX-INF-04 cross-system E2E]
  AXAI03 --> AXINF04 --> AXINF05[AX-INF-05 evidence ledger]
```

- **Production E2E blockers:** BE-07, ML-01 → ML-06 → ML-02, ML-04, worker real-tool activation, FE merge + real API.
- **GraphDB blockers:** AX-INF-01 (Neo4j runtime), AX-BE-01 (contracts), BE-07 (published run graph to project).
- **Lakehouse blockers:** AX-INF-01 (Delta storage), ML-04 (stats parity), AX-BE-01.
- **Frontend integration blockers:** the FE merge, BE-07 (brief read), BE-08 (interview), AX-BE-02/04 (graph and history data).
- **Deployment blockers:** INF-06 worker deploy with real tools; AX-INF-01 for the extension stores.
- **Formal-acceptance blockers:** reviewer sign-offs (none recorded) and the human EV-02 sheets.
- **Independent now (contract exists):** ML-04, ML-05, ML-07, AI-10, AX-BE-01, AX-AI-01, AX-BE-07, AX-BE-05, EV-03 B0, AI-04 routing, FE merge.
- **Needs real people:** SUB-02 video, BIZ-01, AX-INF-00 + C-00 organizer replies, EV-02/EV-03 human sheets, ML-03 labels, all reviews.

**Longest critical path:** ML-01 (8) → ML-06 (6) → ML-02 (8) → AI-06 wiring (1) → product LIVE run (2) → staging deploy (4) → EV-04–07 on staging (6) ≈ **35 h** with one person. **Shortening:** build ML-02 against a small hand-built pack fixture in parallel with ML-01 (they share only the card schema); run ML-06 labelling inside ML-01's build; Samprity takes ML-04/05 so Pantha's chain is only packs + PublishGate. That brings the chain to ~20 h.

## E. 24-hour execution schedule

| Block | Samprity (+ agent) | Pantha | Sazid | Tayeb |
|---|---|---|---|---|
| T+0–2 | This document; AI-04 routing fix; start ML-04 | BE-07 PublishGate design against C-02 | Submit SUB-01 (deadline); start AX-INF-01 | Merge `tayeb/frontend` into main (CI green) |
| T+2–6 | ML-04 + ML-05 with property tests; AX-BE-01 + AX-AI-01 contracts | BE-07 PublishGate + export; review ML-04 | Worker real-tool activation; AX-INF-01 compose + flags | Real auth + studies + sources API |
| T+6–10 | AI-10 interview node; EV-03 B0 arm; AX-BE-02 graph repo (on AX-INF-01) | ML-01 pack build | AX-INF-01 staging; INF-07 tracing | Runs + SSE + plan approval on real API |
| T+10–14 | AX-BE-03 Graph RAG; AX-BE-04 lakehouse; ML-07 | ML-06 + ML-02 selector | AX-BE-07 watchlist; AX-INF-02 projections | AX-FE-01 genome explorer (mocks) |
| T+14–17 | **Integration:** wire ML-02/04/05 + BE-07 into the agent; first LIVE Bangla run in product | **Integration** with Samprity; BE-08 | Deploy integrated build to staging | Brief + robustness on real data; AX-FE-02 |
| T+17–21 | AX-AI-02/03/05 MCP + analyst graph; AI-12 if provider set; AX-AI-04 | ML-03 set; fixes | EV-04–07 on staging; AX-INF-03 n8n; AX-INF-04 | AX-FE-03/04/05; FE-09; a11y re-run |
| T+21–24 | **Freeze-quality fixes only;** evidence ledger (AX-INF-05); tracker | Fixes | Rollback drill; final deploy + smoke; credential scan | Fixes; 360 px bn check |

At least 4 h a person (T+14–17 and T+21–24) go to integration, regression and fixes, not features.

## F. Definition of done

Every task's acceptance criterion is the one in its source row (09 §1 or 10 §10), and it holds unchanged. Status ladder, used in section G:

1. **Code** — on `main` (or a pushed branch named in G).
2. **Unit** — unit tests pass in CI.
3. **Standalone** — eval runner passes with labelled stand-ins.
4. **LIVE** — the same against a real model, report in `evals/reports/` with SHA.
5. **Integrated** — runs in the product Run worker with real services, no stand-ins.
6. **Deployed** — runs on staging.
7. **Human reviewed** — the human sheet or rubric filled by a real person.
8. **Accepted** — the named reviewer signs off in the task's status file.

A task is reported at the highest rung with evidence. Code existing is rung 1, nothing more. Minimum deliverables for the new extension work: a repository with idempotent writes and workspace-scoped reads, integration tests against the real store, and a flag that leaves the core run unaffected when the store is down.

## G. Live progress tracker

Newest first. Each entry: what changed, rung reached, commit, evidence.

| Time | Task | Change | Rung | Commit | Evidence |
|---|---|---|---|---|---|
| T+15 (15 Dec) | SUB-02 (prep) | Voiceover brief: idea, features, timed shot list on the seeded web app, quotable results with conditions, never-say list. Shot-list screens and the plan approval path clicked through in mock mode. **Video not recorded** | Manual check (mock data) | `a2ed143` | `docs/submission/voiceover-brief.md` |
| T+15 (15 Dec) | FE-12 (Tayeb, FYI) | Fixed garbled quote marks and a dash in three English strings on the landing and How it works pages (`landing-messages-en.ts`). Text only | Typecheck + browser check | `bb17e89` | `apps/web/src/landing-messages-en.ts` |
| T+14 (15 Dec) | AX-AI-06 | Method page now labels each addition (map, Graph RAG, lakehouse, projection job, Insights API, extra MCP tools, real stats/citations, quality warnings, interviews) with its real status, adds EV-03 (baseline more diverse; coverage 8/8 vs 4/8) and ML-07 (no graph gain); demo caption sheet EN/BN; `check_ledger.py` also rejects overclaiming phrases in public pages (tested by planting one). **Video not recorded; Bangla captions unchecked** | Script check | `1efdd90` | `docs/method-and-results.md`, `docs/submission/demo-labels.md` |
| T+13 (15 Dec) | AX-INF-05 | Evidence ledger: every capability we might claim with owner, highest verified level (none Integrated/Deployed/Accepted), commit, code path, test or report, and what is not yet true; never-claim list (incl. "more diverse panel", "Graph RAG improves retrieval"). `check_ledger.py` passes: 50 paths, 27 commits, 0 problems. **Rubric fields and demo timestamps wait on AX-INF-00 and SUB-02** | Script check | `ec6ae17` | `docs/submission/evidence-ledger.md` |
| T+12 (15 Dec) | EV-03 | A1 single agent (`evals/ev03/a1.py`, one tool loop, no Critic) and Full − Critic (eval-only `Deps.ablation_no_critic`; product never sets it) added to `run_ev03.py --arms`. FAKE smoke on G1, G4: all four arms complete. **No LIVE runs (no budget); FAKE numbers are not results** | Unit (2 tests) + FAKE run | `822a226` | `evals/ev03/README.md`, `evals/reports/2026-12-15-419205d-ev03-B0-A1-Full-Critic-FAKE.json` |
| T+11 (15 Dec) | AX-BE-06 | Deterministic simulation-quality flags (`bebshax/ml/quality.py`): DUPLICATE_RESPONSES, INVALID_RATE, ATTRIBUTE_CONFLICT, HOMOGENEITY; every flag says it is about the simulated panel only; nothing dropped, repaired or scored. Unit tests: planted duplicates/conflicts/invalid/unanimous answers flagged, normal fixture untouched and unflagged, order-independent, contract-valid. **Not yet shown to users: needs wiring into the published brief or snapshot and AX-FE-03** | Unit | `c74f31a` | `tests/unit/ml/test_quality.py` |
| T+10 (15 Dec) | AX-INF-02 | Projection job: `enqueue_projection` writes GRAPH + LAKEHOUSE outbox rows (idempotent per version); `drain` builds the run record from Postgres (responses, stats, claims, citations with response ids mapped, cited source chunks, events, usage) and projects it; job kind `projection.drain` registered in the worker. Real Postgres + Neo4j + Delta: lakehouse snapshot written, evidence claim → chunk SUPPORTED_BY, synthetic claim only DERIVED_FROM, retries then GRAPH_FAILED, STALE on newer versions, NOT_PUBLISHED refused, run status never touched. **Nothing enqueues yet in the product: PublishGate (BE-07, Pantha) must call it; not deployed** | Postgres + Neo4j + local Delta integration | `848b0fa` | `tests/integration/test_projection_job.py` |
| T+9 (15 Dec) | AX-BE-01 API, AX-BE-04 reads | New `api/insights` routes (tag Insights) on the existing workspace access check: genome (≤2 hops, ≤30 nodes, synthetic flag, projection DISABLED/PENDING/DONE/ERROR), snapshot, history, compare (other-study runs → 404, missing params → 422). Graph off → DISABLED; lakehouse off → 503; core API unchanged. Contract gained 503/422 responses (Spectral: no new problem). Responses validate against the OpenAPI schemas. **Data only appears once a projection job fills the stores (AX-INF-02, open); not deployed** | Postgres + Neo4j + local Delta integration | `e0b8438` | `tests/integration/test_insights_api.py` |
| T+8 (15 Dec) | BE-07 resolve_citation | `PostgresCitationResolver` in `domain/runs/citations.py`: chunk lookups reuse evidence-search eligibility (pinned, READY, retained, same workspace) and check quotes ignoring case/spacing; panel stats and valid panel responses are run-scoped; everything out of scope is NOT_FOUND. Contract-validated outputs. A FAKE run with real search + real resolver: the real citation passes, the planted fake one is UNSUPPORTED. **Not wired into the run worker; PublishGate (Pantha) still open** | Unit + Postgres integration | `2459f88` | `tests/integration/test_citation_resolution.py` |
| T+7 | ML-07 (partial) | Full-text vs hybrid (controlled embeddings) vs graph-assisted on the BE-06 hand-labelled set (20 queries, en+bn), real Postgres + Neo4j. Recall@8: FTS 0.25, hybrid 0.50 (Δ +0.25, CI [0.15, 0.35]), graph arms Δ 0.00 — **Graph RAG shows no improvement here** (one-chunk sources, no published claims). Oracle co-citation diagnostic 0.85 uses labels, not a result. Open: 20 more human labels over G1–G8, contextual-headers arm (not implemented), LIVE embeddings | Local integration, controlled | `ca44b88` | `evals/ml07/README.md` |
| T+7 | EV-03 (partial) | B0 single prompt vs Full, LIVE, G1–G8. Full: completeness +0.25 [0.06, 0.44]; **diversity −0.36 [−0.49, −0.23] → S2 diversity claim dropped per 08 §2**; ~50× tokens. Citation validity not comparable (n=2). Fabricated-claim human audit, A1 and Full−Critic pending | LIVE (automated metrics) | `08411e1` | `evals/ev03/README.md` |
| T+6 | AX-BE-01, AX-AI-01 | Additive contracts: OpenAPI genome/snapshot/history/compare (tag Insights; Spectral adds no new problem), `projection.status` event, optional per-hit `method`/`via` + call-level `retrieval` on search_evidence (baseline output still valid), MCP input schemas for 5 extension tools, `projection_outbox` table (migration 0010, workspace FK cascade, unique per version) | Unit + Postgres migration round-trip | `2a503f5`–`ab32502` | `tests/unit/contracts/test_extension_contracts.py`, `tests/integration/test_projection_outbox.py` |
| T+6 | AX-BE-03, AX-AI-02 | Graph RAG: baseline search → bounded walk (≤8 seeds, 2 hops, ≤30 candidates, BELONGS_TO / published-claim SUPPORTED_BY, Chunk targets only) → Postgres resolves text under run eligibility → RRF fusion, dedupe, per-hit method/via. Neo4j off → DISABLED, Neo4j down → UNAVAILABLE with baseline hits. Search limit untouched. Integration: graph adds 2 eligible chunks full-text missed, foreign-workspace link ignored, Evidence Analyst stores GRAPH provenance. **Not wired into the run worker; quality gain not yet measured (ML-07)** | Unit + local Postgres+Neo4j integration | `eae2ac5` | `tests/integration/test_graph_rag.py` |
| T+6 | AX-BE-04 | Lakehouse hardening (agent branch, merged): schema refusal before any write, 5 workspace-scoped DuckDB analytics (test/degraded runs excluded by default), count-based retention with re-pinned snapshots, provenance + exact ML-04 parity checks. Fixed silver claim kind/verdict being null. **Local Delta only; no API, job or cloud storage** | Unit (local Delta/DuckDB) | `5ae1f6b`–`a0e3403`, merge `757d7f5` | `tests/unit/lakehouse/` (27 tests) |
| T+6 | AX-AI-03, AX-AI-05 | Extended MCP on the existing server/auth: get_genome_neighbors, get_segment_hypotheses, get_research_snapshot, compare_studies, check_claim_support; all read-only, stranger → "Not found.", withheld claims hidden, graph/lakehouse off → that tool says unavailable. **No recorded client transcript; /mcp still not mounted in the API** | Local Postgres+Neo4j integration | `d2226e6`–`eb38b30`, merge `373fe61` | `tests/integration/test_mcp_extended.py` |
| T+6 | Regression | 531 unit tests, ruff, import rules (9 kept), contract fixtures; 7 integration tests for outbox, graph, Graph RAG, MCP. Full Postgres integration suite not re-run | — | pushed `373fe61` | — |
| T+5 | AX-INF-01 (local), AX-BE-02 | Java 21.0.13.1 (Temurin) and Neo4j Community 5.26.19 installed outside the repo (`E:\bebshaX\tools`), SHA-256 verified, bound to 127.0.0.1, usage reporting off. Graph model + Neo4j repository: composite uniqueness per label, MERGE projection, version reconcile, run/source purge, bounded 2-hop/30-node traversal, NEO4J_URI feature flag. Tested on the real server with an actual FAKE run: idempotent replay, update reconcile, deletes, workspace isolation, evidence-only SUPPORTED_BY | Unit + local Neo4j integration | `3f97871`–`43fc8e3` | `tests/integration/test_graph_neo4j.py` (skips without NEO4J_URI) |
| T+4 | AI-10 | Interview session (identity card + survey facts, memory 0.6·cos + 0.25·recency + 0.15·importance, 4-turn limit, untrusted question, SYNTHETIC label) and drift detector. Scripted: recall 10/10, FPR 0/10. LIVE (gpt-4o-mini, 6 interviews, 141 checkable facts): 1 flagged, a real slip. The LIVE run also exposed a detector bug (returning to the card value was flagged), fixed in `cb327d8` | Standalone LIVE | `287028f`–`cb327d8` | `evals/reports/2026-12-14-cb327d8-ai10-FAKE.md`, `evals/reports/2026-12-14-cb327d8-ai10-LIVE.md` |
| T+3 | AX-BE-04 | Delta Bronze/Silver/Gold + DuckDB reads; MERGE dedupe; pinned snapshots; scoped reads; purge with re-pinning. 3 acceptance tests on real FAKE runs. Neo4j still blocked: no Docker or Java on this machine | Unit (local Delta) | `ed8f0e9`–`6323034` | `tests/unit/lakehouse/` |
| T+2 | ML-04, ML-05 | Seeded percentile bootstrap, paired deltas, DIST, normalised-entropy diversity; robustness verdicts. A row-order bug found and fixed before commit. 10/10 planted cases; full FAKE workflow publishes on them | Unit | `a5a4a8c`, `2263a92`, `3814aae` | `tests/unit/ml/`, `tests/unit/agents/test_real_stats.py` |
| T+1 | AI-04 | Classifier on REASONING tier only. LIVE mixed route: 27/27 policy + 11/11 plans PASS; G8 + G8-bn PUBLISHED PASS | LIVE (standalone) | `86d850b`, `a261617` | `evals/reports/2026-12-14-86d850b-ai04-live.md`, `evals/reports/2026-12-14-3814aae-ai08-LIVE-focused.md` |
| T+0 | — | Baseline audit; remote main `07fe18b`; `tayeb/frontend` 37 commits unmerged; no open teammate work on BE-07/ML-* found on any branch | — | `07fe18b` | this document |

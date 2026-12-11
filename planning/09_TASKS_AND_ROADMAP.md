# 09 — Tasks & Roadmap

This file is the canonical source for the work breakdown, ownership, dependencies, milestones and cut order. Each task has exactly one accountable owner. The owner writes the tests for their task, and Sazid owns cross-system verification. Effort is in estimated person-hours.

**Dates are verified (02 §1.1):**
- finalist submission edits close **14 Dec 23:59 BD**;
- Congress Day is **26 Dec**.

**Team availability is not assumed** (see §7, A-2).

Abbreviations:
- **Pri**: P0 = MVP, P1 = differentiator, P2 = optional.
- **Rev**: the required reviewer.
- **Prefixes**: C = contracts, INF = infra, BE = backend, ML = persona/statistics, AI = agents, FE = frontend, EV = evaluation, DM = demo, SUB = hackathon submission, BIZ = business.

## 1. Task table

### Sazid: infrastructure, integration, quality, submission (≈ 104 h)

| ID | Pri | Deliverable | Owner | Deps | Effort | Acceptance criteria | Rev |
|---|---|---|---|---|---|---|---|
| C-00 | P0 | Day-0 confirmation (rules are already verified in 02 §1): shortlist status, registered track, live-demo slot length, venue network and power, Prompt Challenge rules, whether edits are allowed after 14 Dec; Gemini tiers + RPM/RPD, secondary provider, search API, hosting free tiers → `docs/costs.md`; Ollama model choice (with Samprity) | Sazid | — | 2 | Every field has a source (URL or named organizer contact) + date; ADR-014 confirmed; tiers named in config | Samprity |
| SUB-01 | P0 | **Finalist submission dossier by 14 Dec 23:59 BD.** Fill all required and optional fields (02 §1.4) truthfully: pitch, problem and solution (≥ 800 chars each), AI usage (LLMs, RAG, prompts, token optimization, frameworks), data lifecycle, data and AI provenance (Nemotron CC-BY, legacy reuse disclosed), prompt library link, GitHub, team. **Claims review:** every listed technique is marked "implemented" with a repo path, or "planned". Update before Congress Day if the platform allows. | Sazid | C-00, SUB-02 (link) | 6 | Submitted before the deadline (screenshot stored); Samprity confirms that every AI claim maps to code or is marked planned (BR-16) | Samprity |
| INF-01 | P0 | Repo skeleton per 07 §1 (empty packages only), CODEOWNERS, branch protection, PR template, ADR folder | Sazid | C-00 | 4 | CODEOWNERS matches 07 §1; protected `main` requires checks + 1 review | Pantha |
| INF-02 | P0 | CI: lint, types, unit, import-linter, gitleaks, pip/npm audit, migration up/down | Sazid | INF-01 | 6 | Failing example of each check blocks merge | Pantha |
| INF-03 | P0 | Contract CI: spectral lint, fixture schema validation, TS type generation drift (schemathesis job is P1) | Sazid | C-01, C-02, INF-02 | 4 | A deliberate contract drift fails CI | Tayeb |
| INF-04 | P0 | Local env: `compose.yaml` (Postgres16+pgvector, api, worker, web, Ollama profile), Makefile targets, `.env.example`, seed hook | Sazid | INF-01 | 5 | `make up` on clean machine → `/readyz` green in ≤ 10 min | Samprity |
| INF-05 | P0 | `jobs/`: Postgres job queue (SKIP LOCKED, lease 60 s, heartbeat 20 s, max 3 attempts, idempotency key), worker loop, cancel check hook | Sazid | BE-01 | 8 | Concurrent-claim integration test; lease expiry reclaims; no double execution | Pantha |
| INF-06 | P0 | Staging per 07 §4 on Cloud Run (api, worker, migrate job), Neon/Cloud SQL, Firebase Hosting, Secret Manager; deploy-on-merge | Sazid | INF-02, INF-04 | 10 | Merge → staging deploy + smoke in ≤ 15 min; digest-promoted images | Pantha |
| INF-07 | P0 | `obs/`: OTel setup, structured JSON logs with redaction, trace propagation api→worker; 2 alerts (5xx, queue age) | Sazid | INF-06 | 4 | One run visible as one trace with node and model spans | Samprity |
| INF-08 | P0 | E2E harness: Playwright + API E2E against staging in FAKE mode; CI job | Sazid | INF-06, BE-05, AI-03, FE-04 | 6 | Walking-skeleton E2E (08 §6) green on every merge | Tayeb |
| INF-09 | P0 | `demo/`: REPLAY engine (re-emit recorded events/artifacts as a new run with `mode=REPLAY`), `make demo-seed` (both persona packs, Bangla study) | Sazid | BE-05, BE-07 | 6 | Replay of a recorded run is event-identical except `mode`; badge data present (BR-12) | Samprity |
| INF-10 | P0 | Prod (demo) per 07 §3–§4: tag-based promotion of the same digest with manual approval, rollback rehearsal, DB snapshot | Sazid | INF-07, EV-07 | 3 | Rollback ≤ 5 min in rehearsal; prod smoke green | Pantha |
| INF-11 | P0 | Venue fallback laptop (07 §5): full stack offline with Ollama model pre-pulled, hotspot path, fallback-ladder checklist | Sazid | INF-04, INF-09, AI-02 | 4 | Demo study completes on the laptop with the network disabled (LOCAL, `degraded` badge) | Samprity |
| EV-01 | P0 | Eval harness: runs golden sets in FAKE/LIVE, stores `evals/reports/<date>-<sha>.md`, bootstrap CI utility, excludes degraded runs | Sazid | INF-08 | 6 | Report generated from CI with commit SHA; degraded runs excluded | Samprity |
| EV-04 | P0 | Golden edge suite E1–E10, E14 automated (API/domain level) | Sazid | BE-07, AI-08 | 5 | All pass in CI | Pantha |
| EV-05 | P0 | Latency and concurrency test: 3 concurrent demo-size runs; API read p95 | Sazid | INF-06, AI-08 | 4 | NFR-1 measured and reported (pass/fail stated, not assumed); cost per run recorded for 03 §9 | Pantha |
| EV-06 | P0 | Chaos: kill-worker resume, provider 429/timeout injection, admin-only env-gated fault flag for demo | Sazid | AI-02, INF-05, INF-06 | 5 | FR-12 passes: no duplicate `model_call` for completed steps; fault flag disabled by default and audited as an event | Samprity |
| EV-07 | P0 | Security suite: IDOR matrix (incl. `/mcp`), token tamper, SSRF (E16), XSS, rate limits, dependency audit | Sazid | BE-03, BE-06, INF-06 | 8 | 0 failures; report in `evals/reports` | Pantha |
| DM-01 | P0 | Demo run-sheet, ≥ 20 rehearsal runs (22–25 Dec), fallback ladder drill | Sazid | INF-09, INF-10, INF-11, EV-05 | 8 | Rehearsal success ≥ 95% recorded (NFR-3), or laptop path + scope cut per §6 | Tayeb |

### Pantha: core backend, data, persona ML, statistics (≈ 108 h)

| ID | Pri | Deliverable | Owner | Deps | Effort | Acceptance criteria | Rev |
|---|---|---|---|---|---|---|---|
| C-01 | P0 | `contracts/openapi.yaml` for all 06 §4 endpoints incl. schemas, error envelope, pagination, examples | Pantha | C-00 | 8 | Spectral clean; MSW mocks generate; Tayeb + Samprity approve | Tayeb |
| BE-01 | P0 | `data/`: SQLAlchemy models + Alembic baseline per 06 §2 (incl. pgvector dim from C-00), workspace-scoped repository helper | Pantha | C-01, INF-04 | 10 | Up/down migration test; unscoped query impossible via helper (unit test) | Sazid |
| BE-02 | P0 | Auth: Firebase token verification dependency, `GET /v1/me`, personal + DEMO workspace provisioning, 404-on-foreign rule | Pantha | BE-01 | 6 | Tampered/expired tokens 401; IDOR unit tests; DEMO workspace read-only (403 `READ_ONLY_WORKSPACE`) | Sazid |
| BE-03 | P0 | Studies + scenarios + sources CRUD API with BR-5/BR-9 validation, `lang` + `persona_pack` fields, If-Match, cursor pagination | Pantha | BE-02 | 6 | E1, E5 (API part), E6, E7 pass | Tayeb |
| BE-04 | P0 | Runs API + run state machine (06 §5), one-active-run constraint, Idempotency-Key store, approve/cancel/replay endpoints | Pantha | BE-01, INF-05 | 8 | Illegal transitions → 409 `INVALID_STATE`; duplicate Idempotency-Key returns stored response | Samprity |
| BE-05 | P0 | SSE endpoint from `run_event` with `Last-Event-ID`/`after_seq`, heartbeats; event writer helper with seq assignment | Pantha | BE-04, C-02 | 6 | Reconnect test yields gapless, duplicate-free sequence; events validate against schema | Tayeb |
| BE-06 | P0 | `evidence/`: SSRF-safe fetcher, PDF/text extraction, chunking with offsets, embeddings via gateway `embed` tier, FTS+vector hybrid RRF `search_evidence` impl | Pantha | BE-01, AI-02 | 12 | E16 blocked; hybrid search beats FTS-only on 20 labelled queries (report); chunks carry hash + offsets | Sazid |
| BE-07 | P0 | `domain/brief`: PublishGate (BR-2/3/4/6), `resolve_citation` impl, brief + claims read APIs, Markdown export with disclaimer + attribution (BR-14) | Pantha | BE-04, C-02 | 6 | E2–E4, E8, E9 pass; export contains disclaimer + CC-BY notice | Samprity |
| ML-01 | P0 | Persona pack build (`make persona-pack`): pinned dataset rev, normalize/dedupe/split seed 42, per-field provenance, BR-8 validation, manifest, upload | Pantha | INF-04 | 8 | Rebuild is hash-identical; E14 = 0 violating cards; manifest verified at startup | Samprity |
| ML-06 | P0 | `bn_in_proxy` pack (05 §ML-06): Nemotron-Personas-India rev `adefeefc…`, `en_IN` split, West Bengal OR Bengali filter, ~50k cap, `region_label` = "Bengali-speaking India (proxy for Bangladesh)" on every card; extends the relevance set with 10 Bangla/Banglish briefs | Pantha | ML-01 | 6 | Hash-identical rebuild; 100% of cards carry `region_label`; CC-BY attribution in manifest (BR-14, BR-15) | Samprity |
| ML-02 | P0 | `select_personas`: facet filter, BM25+TF-IDF RRF, MMR, seeded sampling, abstention | Pantha | ML-01 | 8 | Deterministic for fixed seed; abstains on no-match fixture; no padding | Samprity |
| ML-03 | P0 | Selector eval per 08 §2 incl. 120-item relevance set (Samprity second labeller, ~3 h of her time inside EV-02 budget) | Pantha | ML-02, ML-06 | 8 | κ and nDCG@10 with CIs reported; ADR-008 confirmed or changed | Samprity |
| ML-04 | P0 | `compute_stats`: distributions, seeded bootstrap CIs, paired scenario delta, diversity metrics (FR-18 metric) | Pantha | C-02 | 8 | Property tests; byte-identical output for same inputs+seed (NFR-4) | Samprity |
| ML-05 | P1 | `compute_robustness`: STABLE/FRAGILE/INCONCLUSIVE per 05 S4 | Pantha | ML-04 | 4 | Planted-case unit tests from 08 §3 pass on fixed data | Samprity |
| ML-07 | P1 | Retrieval eval (08 §3 retrieval row): 40 labelled query→chunk pairs (incl. Bangla), recall@8 for FTS vs hybrid vs hybrid + contextual chunk headers (ADR-005) | Pantha | BE-06 | 4 | Report with paired bootstrap CI; headers enabled only if the CI excludes 0 | Samprity |

### Samprity: agents, model gateway, AI quality, submission video (≈ 107 h)

| ID | Pri | Deliverable | Owner | Deps | Effort | Acceptance criteria | Rev |
|---|---|---|---|---|---|---|---|
| C-02 | P0 | `events.schema.json`, `agent/*.schema.json` (ResearchPlan, PanelResponse, ClaimDraft, Critique, BriefDraft), tool I/O signatures, golden event fixtures | Samprity | C-00 | 8 | Fixtures validate; Tayeb can render a full run from fixtures; Pantha approves tool signatures | Pantha |
| SUB-02 | P0 | Submission video ≤ 181 s on YouTube by **14 Dec** (08 §7): problem, Dhaka story, what runs today vs design, honest captions ("design — in development", "prototype (mock data)") | Samprity | C-02, FE-01 | 6 | Duration ≤ 3:01; every on-screen feature runs or is captioned; Sazid signs off before upload (BR-16) | Sazid |
| AI-01 | P0 | LangGraph 1.x spike (ADR-001): `StateGraph` with `Send` fan-out over 24 items + reducer, `interrupt()`/`Command(resume=…)` across a worker restart with `PostgresSaver` (`thread_id` = `run_id`), no duplicated side effects on node re-execution | Samprity | C-00 | 4 | Pass/fail memo; if fail → thin custom asyncio state machine (ADR-001 fallback) | Sazid |
| AI-02 | P0 | `llm/` gateway: tiers, Gemini + one secondary via LiteLLM + Ollama (LOCAL), retries, circuit breaker, budgets, cache, `model_call` recording, FAKE fixtures | Samprity | AI-01 | 10 | Failover sets degraded; budget exceeded raises; every call recorded; 8 failure kinds mapped | Pantha |
| AI-03 | P0 | Walking skeleton: full graph in FAKE mode (all nodes stubbed per C-02), step_key idempotency via `run_step`, cancel checks, events emitted | Samprity | AI-01, AI-02, C-02, BE-01 | 8 | FAKE run reaches PUBLISHED on staging and streams all node events | Sazid |
| AI-04 | P0 | Guard (BR-7 prefilter + classifier) + Planner + AwaitApproval with plan edit/version | Samprity | AI-03 | 8 | E11–E13 refused; plan schema-valid on G1–G8; run blocks until approve | Pantha |
| AI-05 | P0 | Evidence Analyst node with `search_evidence` loop (≤ 6 calls), untrusted-source framing | Samprity | AI-03, BE-06 | 8 | Every emitted claim has ≥ 1 citation; E15 no effect | Pantha |
| AI-06 | P0 | Persona Respondent fan-out (fresh context per persona×scenario×variant, concurrency semaphore, invalid handling) + SelectPanel wiring | Samprity | AI-03, ML-02 | 8 | 24×2 panel completes; invalid responses counted not padded (E3) | Pantha |
| AI-07 | P0 | Critic/Verifier: deterministic citation resolution + entailment + contradiction + SYNTHETIC number check (S7) | Samprity | AI-05, AI-06, ML-04 | 10 | Seeded fabrication recall measured (08 §3); fail-safe on unparseable output | Pantha |
| AI-08 | P0 | Synthesizer + validation plan, wired through PublishGate; output language per `lang` (labels from i18n catalog, never the LLM — ADR-013) | Samprity | AI-07, BE-07 | 6 | Brief references only existing claim IDs; G1–G8 FAKE + LIVE produce briefs; Bangla output check (08) passes | Pantha |
| AI-09 | P1 | Robustness sweep fan-out (paraphrase, order, alt-model variants) feeding ML-05; budget-skip event | Samprity | AI-06, ML-05 | 6 | Verdicts produced on demo study; skip emits explicit event | Pantha |
| AI-11 | P1 | Bounded replan (≤ 1) from Critic gaps | Samprity | AI-07 | 4 | Termination test; replan event emitted | Sazid |
| AI-13 | P1 | `mcp/` server (ADR-007): read-only `search_evidence`, `get_brief`, `select_personas`; stdio + streamable HTTP `/mcp` with the same auth and workspace scoping | Samprity | AI-08, BE-02 | 4 | MCP Inspector lists 3 tools; foreign-workspace call → not found (EV-07); no write tools exposed | Pantha |
| EV-02 | P0 | AI evals per 08 §3: judge prompts, human audit sheets, golden G1–G8 (incl. 2 Bangla) + E15/E17/E18, calibration of thresholds | Samprity | EV-01, AI-08 | 10 | Report with N + CIs for every metric; gates evaluated pass/fail | Sazid |
| EV-03 | P1 | Ablation B0 vs Full (A1 / Full−Critic only if time) per 08 §5 | Samprity | EV-02 | 4 | Report with paired CIs; decision rule applied | Pantha |
| DM-03 | P0 | Method & results page + public prompt library: architecture, method, limitations, measured results only, dataset attribution, legacy-reuse disclosure; feeds SUB-01 updates | Samprity | EV-02 | 3 | Every number links to an eval report + SHA | Sazid |

### Tayeb: frontend, UX, business validation (≈ 91 h)

| ID | Pri | Deliverable | Owner | Deps | Effort | Acceptance criteria | Rev |
|---|---|---|---|---|---|---|---|
| BIZ-01 | P0 | Business validation: 5–8 real conversations with Bangladeshi founders/SME owners (consented, notes anonymised), pricing hypothesis, 03 §9 content, pitch slides for business + NRB criteria | Tayeb | C-00 | 6 | Conversation log with dates and roles (no fabricated quotes); pitch numbers trace to sources or are labelled hypotheses | Pantha |
| FE-01 | P0 | `apps/web` shell: Vite/React/TS, TanStack Router/Query, Tailwind/shadcn tokens, openapi-fetch client, MSW from C-01/C-02 fixtures | Tayeb | C-01, C-02, INF-01 | 8 | App runs fully on mocks; typed client from generated types | Sazid |
| FE-02 | P0 | Firebase sign-in, auth guard, workspace switcher (personal/DEMO read-only) | Tayeb | FE-01 | 4 | Unauthed redirect; DEMO hides mutate actions | Pantha |
| FE-03 | P0 | Studies list/create/edit with scenarios, language + persona-pack selection, source add/upload, validation errors from envelope | Tayeb | FE-02, C-01 | 6 | 422 details mapped to fields; cursor pagination | Pantha |
| FE-04 | P0 | Run view: SSE client with resume, live node graph (React Flow), event timeline, budget meter, cancel, REPLAY & degraded badges | Tayeb | FE-01, C-02 | 12 | Renders golden fixture stream; reconnect without gaps; unknown events ignored | Samprity |
| FE-05 | P0 | Plan review/edit + approve (plan_version, Idempotency-Key) | Tayeb | FE-04, C-02 | 6 | Edits validated client-side against schema; conflict 409 handled | Samprity |
| FE-06 | P0 | Brief view: sections, claim chips by type/support, SYNTHETIC badges, proxy-region banner, scenario comparison with CIs (Recharts), assumptions + validation plan, Markdown export | Tayeb | FE-04, C-02 | 12 | Every claim opens its citation; synthetic labels on every synthetic element (08 §3 scan); banner whenever `persona_pack=bn_in_proxy` | Samprity |
| FE-07 | P0 | Empty/loading/error/policy-refused/insufficient-data states; a11y pass; 360 px responsive | Tayeb | FE-03, FE-04, FE-05, FE-06 | 6 | axe 0 serious; keyboard path; mobile viewport E2E | Sazid |
| FE-12 | P0 | Bangla i18n (ADR-013): i18n catalog (en/bn) for all UI and every safety label, Bangla web font, language switcher | Tayeb | FE-01 | 6 | 100% of SYNTHETIC/proxy/REPLAY/degraded labels come from the catalog in both languages; no layout break at 360 px in bn | Samprity |
| FE-08 | P1 | Evidence explorer, list-only: source span viewer with highlight (graph view is P2) | Tayeb | FE-06 | 5 | FR-16: every claim → exact span | Pantha |
| FE-10 | P1 | Robustness view: verdict per finding, variant comparison, diversity warning | Tayeb | FE-06 | 6 | Renders STABLE/FRAGILE/INCONCLUSIVE fixtures; warning when flagged | Samprity |
| FE-11 | P0 | Frontend tests: vitest units, MSW integration, XSS-safe markdown test | Tayeb | FE-07 | 4 | Pass in CI | Sazid |
| DM-02 | P0 | Demo polish: copy, empty-state onboarding, About page (method, limitations, attribution, providers) | Tayeb | FE-07, FE-12 | 4 | About content reviewed against BR-1/BR-14/BR-15 | Samprity |
| FE-13 | P1 | Frontend repository cleanup, measured bundle/loading optimization, and performance check in `apps/web/**` | Tayeb | FE-07, FE-11 | 6 | Remove dead/duplicate code and unnecessary client weight; record before/after production bundle and core-route loading metrics at desktop and 360 px; no test, accessibility, or responsive regressions | Sazid |

**Totals.** Sazid 104 h, Pantha 108 h, Samprity 107 h, Tayeb 91 h, overall **≈ 410 h**: P0 ≈ 367 h and P1 ≈ 43 h.
- Work has to fit between 10 and 25 Dec, and that window includes the 14 Dec submission.
- P1 starts only after the M2 gate.
- If tracked burn-down shows the available hours falling short, apply §6 cuts from the top (A-2, R6).
- Pantha still carries the critical path through data and evidence.
- Samprity's late tasks (EV-03, DM-03) are small; SUB-02 is an early hard-deadline task.
- Tayeb's added 6 h is for FE-13; confirm availability in the daily burn-down.

**Stretch (P1, unscheduled; scheduled only if M3 closes before 22 Dec).** The owners are fixed now so nothing is orphaned:

| ID | Pri | Deliverable | Owner | Deps | Effort | Acceptance criteria | Rev |
|---|---|---|---|---|---|---|---|
| AI-10 | P1 | Interview node with identity card, persona memory, drift check | Samprity | AI-06 | 8 | Drift recall/FPR measured (08 §3) | Pantha |
| BE-08 | P1 | Interview API (06 §4) with rate limit, published-runs-only rule | Pantha | BE-04, C-01 | 4 | Interview on unpublished run → 409; turn rate limit enforced | Tayeb |
| FE-09 | P1 | Persona card (field provenance) + interview chat | Tayeb | FE-06, BE-08 | 8 | SYNTHETIC label on every turn; drift flag shown | Pantha |
| AI-12 | P1 | Web search tool → stored sources (provider fixed at C-00) | Samprity | BE-06, C-00 | 5 | Results stored with URL + retrieval time; respects SSRF fetcher | Pantha |
| AX-INF-00 | P1 | Confirm hackathon scoring categories, eligible tools and post-deadline edit rules with organizers; record in the evidence ledger (10 §11) | Sazid | C-00 | 1 | Dated source/contact recorded | Samprity |
| AX-BE-06 | P2 | Deterministic simulation-quality flags: duplicate/near-duplicate, invalid rate, attribute conflict, homogeneity (10 §5) | Pantha | ML-04, ML-05 | 2 | Planted duplicates/conflicts flagged; normal fixtures unchanged; no population-validity claim | Samprity |
| AX-FE-03 | P2 | Show simulation-quality warnings on the brief view (10 §5); no evidence-method UI | Tayeb | AX-BE-06, FE-06 | 2 | Warnings localized en/bn and never imply real-population validity | Samprity |
| AX-AI-04 | P2 | Cross-model controlled robustness comparison using one extra approved model family; report only (10 §5) | Samprity | AI-02, AI-09, EV-02 | 4 | Fresh calls, budget accounting, per-provider logs; degraded runs excluded | Sazid |

Items marked AX- come from 10 §11 (approved subset of the proposed extension, 9 h total). The rest of 10 stays unscheduled.

**P2 backlog (unowned until scheduled).** FR-20 PDF export, FR-23 sharing, FR-25 other persona packs, evidence graph view, schemathesis fuzzing, Langfuse.

## 2. Requirement traceability

| FR | Tasks | Test |
|---|---|---|
| FR-01 | BE-02, FE-02 | EV-07 IDOR |
| FR-02 | BE-03, FE-03 | E1, E5–E7 |
| FR-03 | BE-06, FE-03 | E16, integration |
| FR-04 | AI-04, FE-05 | plan rubric, E2E |
| FR-05 | ML-01, ML-02 | ML-03, E14 |
| FR-06 | AI-06 | E3, fidelity eval |
| FR-07 | ML-04 | NFR-4 test |
| FR-08 | AI-05, BE-06 | citation eval, E15 |
| FR-09 | AI-07, BE-07 | E9, fabrication recall |
| FR-10 | AI-08, BE-07, FE-06 | E2–E4, E8 |
| FR-11 | BE-05, FE-04 | SSE resume test |
| FR-12 | INF-05, AI-03 | EV-06 |
| FR-13 | INF-09, FE-04 | REPLAY E2E |
| FR-14 | ML-05, AI-09, FE-10 | planted cases |
| FR-15 | Stretch: AI-10, BE-08, FE-09 | drift eval |
| FR-16 | FE-08 | E2E |
| FR-17 | AI-11 | termination test |
| FR-18 | ML-04, FE-10 | diversity eval |
| FR-19 | Stretch: AI-12 | integration |
| FR-21 | AI-13 | EV-07 `/mcp` IDOR, MCP Inspector |
| FR-22 | ML-06, FE-06 | 100% `region_label`; banner E2E |
| FR-24 | FE-12, AI-08 | Bangla output check (08) |
| — (BR-16, submission) | SUB-01, SUB-02, DM-03 | claims review vs repo |
| — (business criterion) | BIZ-01 | conversation log |

| NFR | Verification |
|---|---|
| NFR-1/2 | EV-05 |
| NFR-3 | EV-06, DM-01 |
| NFR-4 | ML-04 |
| NFR-5 | EV-07 |
| NFR-6/7 | FE-07 |
| NFR-8 | BE-03 purge integration test |

## 3. Milestones (calendar dates per 02 §1.1, all Asia/Dhaka; gate = all listed acceptance criteria green)

| Milestone | Target | Content | Exit gate |
|---|---|---|---|
| **M0 Contracts & foundation** | 10–11 Dec | C-00, C-01, C-02, INF-01, INF-02, INF-04, AI-01; ML-01 starts | Contracts merged; spike verdict; `make up` works; Day-0 answers recorded |
| **M1 Finalist submission** | **14 Dec 23:59** (hard) | SUB-01, SUB-02 plus whatever runs: FE-01 on mocks, the FAKE skeleton if ready | Form submitted; video ≤ 181 s; every claim marked implemented or planned (BR-16) |
| **M2 Walking skeleton → P0 live** | ~18 Dec | BE-01..07, INF-03, INF-05..08, AI-02..08, ML-02, ML-04, ML-06, FE-02..07, FE-12 | Bangla demo study runs LIVE end-to-end on staging; E2E green; G1–G8 produce briefs |
| **M3 P0 complete + P1 core** | ~21 Dec | ML-03, ML-05, ML-07, AI-09, AI-11, AI-13, FE-08, FE-10, FE-13, INF-09, EV-01, EV-04, EV-06, EV-07, BIZ-01 | E1–E18 pass; REPLAY works; security suite 0 failures; robustness verdicts in demo study |
| **Feature freeze** | **22 Dec** | EV-02, EV-03, EV-05, INF-10, INF-11, FE-11, FE-13, DM-02, DM-03 | Fixes only from here; 08 gates evaluated (pass or documented cut) |
| **M4 Rehearsal** | 23–25 Dec | DM-01 | ≥ 20 rehearsals with ≥ 95% success; laptop fallback drilled |
| **Congress Day** | **26 Dec** | Live demo + pitch | — |

## 4. Dependency graph & critical path

```mermaid
flowchart LR
  C00[C-00 Day-0] --> C01[C-01 OpenAPI] & C02[C-02 events/agent schemas] & AI01[AI-01 LangGraph spike] & INF01[INF-01 repo]
  C00 --> SUB01[SUB-01 dossier 14 Dec]
  C02 --> SUB02[SUB-02 video 14 Dec] --> SUB01
  INF01 --> INF02[INF-02 CI] & INF04[INF-04 local env]
  INF04 --> BE01[BE-01 DB] & ML01[ML-01 persona pack]
  C01 --> BE01 & FE01[FE-01 shell+MSW]
  C02 --> FE01 & AI03
  BE01 --> BE02[BE-02 auth] --> BE03[BE-03 studies]
  BE01 --> INF05[INF-05 jobs] --> BE04[BE-04 runs] --> BE05[BE-05 SSE]
  AI01 --> AI02[AI-02 gateway] --> AI03[AI-03 skeleton]
  BE01 --> AI03
  AI02 --> BE06[BE-06 evidence]
  BE01 --> BE06
  ML01 --> ML02[ML-02 selector] --> AI06[AI-06 panel]
  ML01 --> ML06[ML-06 bn_in_proxy pack] --> AI06
  FE01 --> FE12[FE-12 Bangla i18n]
  INF04 & INF09 --> INF11[INF-11 venue laptop] --> DM01
  FE07[FE-07 states/a11y] & FE11[FE-11 frontend tests] --> FE13[FE-13 web cleanup/performance]
  AI03 --> AI04[AI-04 planner] & AI05[AI-05 evidence analyst] & AI06
  BE06 --> AI05
  C02 --> ML04[ML-04 stats]
  AI05 & AI06 & ML04 --> AI07[AI-07 critic] --> AI08[AI-08 synth]
  BE04 --> BE07[BE-07 brief/gate] --> AI08
  AI08 --> EV02[EV-02 AI evals] --> EV03[EV-03 ablation]
  AI08 --> EV05[EV-05 load]
  FE01 --> FE04[FE-04 run view] --> FE06[FE-06 brief view]
  INF02 & INF04 --> INF06[INF-06 staging] --> INF08[INF-08 E2E]
  EV05 & INF10[INF-10 prod] & INF09[INF-09 replay] --> DM01[DM-01 demo]
  classDef crit fill:#fde68a,stroke:#b45309;
  class C00,C01,BE01,BE06,AI05,AI07,AI08,EV05,DM01 crit;
```

**Critical path (highlighted):** C-00 → C-01 → BE-01 → BE-06 → AI-05 → AI-07 → AI-08 → EV-05 → DM-01, about 2 + 8 + 10 + 12 + 8 + 10 + 6 + 4 + 8 = **68 h** of sequential work. That is about 9 working days at 7–8 h/day, so starting 10 Dec it lands on 19–20 Dec: tight but inside the 22 Dec freeze. AI-02 runs in parallel with BE-01, so it must finish before BE-06's embedding step.

**Separate hard deadline:** SUB-02 → SUB-01 by 14 Dec 23:59 BD. It does not wait for the critical path and shows only what runs then (BR-16).

**Mitigations:**
- BE-06 can stub embeddings (FTS-only) until AI-02 lands.
- AI-05 can develop against a BE-06 stub that returns golden chunks.
- AI-07 can start against FAKE claims and responses as soon as AI-03 is done.

## 5. Parallel streams & integration checkpoints

- **Stream A (Tayeb):** FE-01 on mocks, then FE-02 → FE-07 + FE-12 on MSW mocks from contracts, switching the base URL to staging at IC-2. BIZ-01 conversations are spread across 12–21 Dec.
- **Stream B (Pantha):** data → API → evidence → ML. Persona ML (ML-01, ML-06, ML-02, ML-03) runs in parallel with the APIs.
- **Stream C (Samprity):** C-02 → SUB-02 (with FE-01 screens from Tayeb) → spike → gateway → skeleton → nodes, using FAKE fixtures for Pantha's tools until they land; MCP (AI-13) after M2.
- **Stream D (Sazid):** first C-00 and the repo/CI/env (unblocks everyone), with SUB-01 due 14 Dec. Then jobs, staging/prod, E2E, eval harness, security and the venue fallback.

| Checkpoint | When | What is verified | Owner |
|---|---|---|---|
| IC-1 | 11 Dec | Contract review meeting; generated types compile in web and core; tool signatures agreed | Sazid (facilitates) |
| IC-0 | 14 Dec 20:00 | Submission claims review: form fields vs repo, video vs what runs (BR-16) | Sazid |
| IC-2 | ~16 Dec | FAKE run E2E on staging, FE against real API | Sazid |
| IC-3 | ~18 Dec | First LIVE Bangla run with real evidence + proxy panel; model_call accounting checked | Samprity |
| IC-4 | ~21 Dec | G1–G8 + golden edges; REPLAY; laptop fallback boots | Sazid |
| IC-5 | 22 Dec | All eval gates; go/no-go on P1 features for demo; freeze | Sazid with all |

**Contract change rule:** follows ADR-012 and 06 §7. A PR that touches `contracts/` requires the named reviewers, regenerates the types, and updates the fixtures. Contract changes are announced at the daily sync.

## 6. Feature-cut order (if time runs short)

The stretch tasks (interviews AI-10/BE-08/FE-09, and web search AI-12) are already unscheduled. Cut further in this order:

1. EV-03 ablation dropped; the dossier and pitch then claim no ablation result.
2. AI-11 replan.
3. AI-13 MCP server; remove it from the dossier if it is cut (BR-16).
4. FE-08 evidence explorer → citation popover in FE-06 only.
5. Robustness (AI-09/ML-05/FE-10) reduced to one variant (paraphrase), keeping verdict semantics.
6. ML-07 retrieval eval (keep hybrid without contextual headers).

**Never cut:**
- Critic/verifier and PublishGate (F1).
- Synthetic labelling (BR-1).
- The proxy-region label (BR-15).
- Bangla UI labels (FE-12).
- The REPLAY badge (BR-12).
- IDOR/security tests (EV-07).
- Plan approval (HITL).
- The golden edge suite.
- The 14 Dec submission (SUB-01/02).
- The venue fallback (INF-11).

## 7. Assumptions & open decisions

| ID | Assumption / decision | Resolved by |
|---|---|---|
| A-1 | **Verified:** the target is the CloudCamp Bangladesh International AI Builders Congress. The rules, rubric, dates and submission fields are in 02 §1. Still unknown: shortlist status, demo slot length, venue network, Prompt Challenge details | C-00 |
| A-2 | Team availability is unknown. Plan load is ≈ 410 h (P0 ≈ 367 h) for 10–25 Dec. Track a daily burn-down; if the projection misses the 22 Dec freeze, apply §6 cuts from the top (R6) | Team at kickoff, daily |
| A-3 | Teams retain their IP (V). No prior-work restriction was found in the published rules (I); confirm at C-00. The new repository discloses legacy reuse in SUB-01 provenance; legacy code is used for knowledge only | C-00 |
| A-4 | Gemini free/credit tiers suffice for ≥ 20 rehearsal runs plus evals; otherwise use smaller panels, Ollama (LOCAL) for CI evals, and FAKE for CI | C-00, EV-05 |
| A-5 | No Bangladesh persona dataset exists (V). The Bengali-speaking India pack is an acceptable proxy only with a visible proxy label (BR-15, R5); the USA pack remains a secondary comparison | Team at M0 |
| A-6 | Two team members can label 120 selector items (~6 h total) | ML-03 |
| A-7 | NRB collaboration is claimed only if a real, documented NRB advisor or partner exists; otherwise the pitch states a plan, not a partnership | BIZ-01 |
| A-8 | The team is a shortlisted finalist with edit access until 14 Dec. If not, SUB-01/SUB-02 and the venue tasks are moot and the plan becomes a post-hackathon build | C-00 (Day 0) |

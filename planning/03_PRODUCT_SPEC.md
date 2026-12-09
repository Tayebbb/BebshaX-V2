# 03 — Product Specification

Canonical for users, requirements, business rules, priorities and flagship features. Architecture lives in 04/05 and contracts in 06.

## 1. Purpose (reconstructed and corrected)

**Legacy (D L1/L2).** Synthetic persona research. In practice the engineering effort went into free-LLM routing, and evaluations showed empty findings and evidence (L16, A9).

**V2.** BebshaX is an **AI research team for early business decisions**. It turns a concrete decision ("Should we price the meal-kit at 450 or 600 BDT?", "Which of two onboarding concepts should we build?") into a **verified decision brief** that keeps three kinds of content separate:

- **External evidence**: cited sources the user supplied or the system retrieved.
- **Synthetic signals**: distributions from an independently sampled, data-grounded synthetic panel, explicitly labelled *simulation*.
- **Assumptions and gaps**, each paired with a **real-world validation plan** (what to test with real customers next).

BebshaX is *pre-research triage*. It helps a founder decide **what to test, with whom, and why** before spending money on real research. It never claims to measure real demand.

**Hackathon track (ADR-014).** CloudCamp AI Builders Congress → CommerceSphere AI → "Customer Genome": segment-level customer intelligence for SMEs. The first market is Bangladeshi founders, served in Bangla and English (ADR-013).

## 2. Users & problem

| User | Problem today | Value |
|---|---|---|
| **Primary:** early-stage founders / SME owners and product managers, **starting in Bangladesh** (Bangla-first); the legacy scenarios cover tuition, kettles, dermatology and savings apps | Real customer research is slow and costly. Chatbots give confident, uncited, homogeneous "customer" opinions. | Hours instead of weeks to a structured hypothesis map; explicit uncertainty; a prioritized real-world test plan |
| Secondary: student/innovation-program mentors and hackathon judges | Hard to judge whether AI output is trustworthy | Every claim is traceable; robustness is visible |
| Out of scope | Regulated decisions (medical, credit, legal), election or political polling, individual profiling | Refused by policy (BR-7) |

## 3. Core workflow

1. **Frame.** The user creates a *Study*:
   - business context;
   - a decision question;
   - 1–3 options or scenarios (e.g., price A/B, concept A/B);
   - target market facets (region, age band, occupation keywords);
   - optional sources (URLs, PDFs/text up to the configured limit).
2. **Plan.** The Planner proposes a *Research Plan*:
   - hypotheses;
   - panel spec (size, facets);
   - panel questions with a structured response schema;
   - evidence queries;
   - interview probes;
   - a budget estimate.

   The user **edits and approves** the plan (HITL gate).
3. **Run.** The run is visible live. It executes evidence gathering, persona selection, panel fan-out per scenario, statistics (targeted follow-up interviews are stretch, FR-15) and robustness checks.
4. **Verify.** The Critic checks every draft claim against its cited source or panel data. Unsupported claims are downgraded or removed; contradictions are surfaced.
5. **Brief.** The user receives the decision brief:
   - findings by claim type;
   - scenario comparison with intervals;
   - robustness verdicts;
   - contradictions;
   - an assumptions list;
   - a real-world validation plan;
   - an export (Markdown/PDF).
6. **Drill down.** The user opens any claim to see its sources, panel distribution, persona transcripts and the persona's data provenance. They can interview a panel persona directly (labelled simulation; P1 stretch, FR-15).

## 4. Flagship innovations (selected 3)

Scores are 1–5, and Effort/Risk are inverted, so 5 means low effort or low risk. The selection weighs Innovation, Technical Execution and Impact most heavily, matching the official CloudCamp rubric (02 §1.2); the 08 §8 mapping shows how each flagship serves it.

| Candidate | Impact | Originality | Depth | Demo | Feasibility | Effort | Risk | Verdict |
|---|---|---|---|---|---|---|---|---|
| **F1 Verified Decision Brief**: claim ledger + verifier + publish gate | 5 | 4 | 4 | 5 | 4 | 3 | 4 | **Selected** |
| **F2 Synthetic Panel Robustness Lab**: independent sampling, scenario counterfactuals, sensitivity verdicts | 5 | 5 | 5 | 5 | 3 | 3 | 3 | **Selected** |
| **F3 Steerable Live Research Run**: editable plan, approval gate, live graph, resume, labelled REPLAY | 4 | 3 | 4 | 5 | 4 | 4 | 4 | **Selected** |
| Voice interviews | 3 | 3 | 2 | 4 | 3 | 2 | 2 | P2 |
| Auto slide deck | 3 | 2 | 1 | 4 | 4 | 3 | 4 | P2 (Markdown/PDF export instead) |
| Learned segmentation/clustering | 2 | 2 | 3 | 2 | 3 | 3 | 3 | Rejected (M8; facets suffice) |
| Real survey distribution integration | 5 | 3 | 3 | 3 | 2 | 1 | 2 | P2 (validation plan exports a survey draft instead) |

### F1 — Verified Decision Brief

**What it is.** Every sentence-level claim in the brief is a `Claim` record with:
- `type` ∈ {EVIDENCE, SYNTHETIC, ASSUMPTION};
- a support status ∈ {SUPPORTED, PARTIAL, UNSUPPORTED, CONTRADICTED};
- citation IDs.

The Critic node (LLM entailment check + deterministic citation resolution) gates publishing.

**Why it is different.** Chatbots cite inconsistently and mix simulated opinions with facts. Legacy evidence arrays were empty (A9).

### F2 — Synthetic Panel Robustness Lab

**What it is.**
- N personas are each sampled in a **fresh context** under each scenario.
- Responses are structured (Likert, choice, open text).
- The system computes bootstrap intervals and runs a **sensitivity sweep**: paraphrased question, shuffled option order, alternate model tier.
- Each finding gets a verdict: **STABLE**, **FRAGILE** (flips under perturbation) or **INCONCLUSIVE** (intervals overlap).
- Diversity and homogeneity metrics warn about flattening.

**Why it is different.** No dashboard or chatbot reports whether its own "customer insight" survives perturbation. This directly operationalizes the literature risks in 02 §4.

### F3 — Steerable Live Research Run

**What it is.**
- The plan is a typed, editable object.
- The run graph streams node status, tool events and budget consumption.
- The user can approve, edit, cancel or resume.
- Replay of a recorded run is visibly badged **REPLAY**.

**Why it is different.** It makes autonomy observable and controllable, which the winners rewarded (GreenOps, Time-Traveler, DocSync confirmation gates).

**What a conventional chatbot cannot reliably do** (the demo moment):
1. Draw 24 data-grounded personas without identity overlap.
2. Query each independently under 2 scenarios and 3 perturbations.
3. Compute intervals and robustness verdicts reproducibly from a seed.
4. Refuse to publish any claim that does not resolve to stored evidence.

## 5. Business rules (canonical)

| ID | Rule |
|---|---|
| BR-1 | Every synthetic output (persona, response, interview, statistic) carries `provenance.kind = SYNTHETIC` and a visible "Simulation — not real customers" badge. The brief header states this. |
| BR-2 | No claim of the EVIDENCE type is published without ≥ 1 resolving citation to a stored `SourceChunk`. Unresolvable citations make the claim UNSUPPORTED (legacy L17-9). |
| BR-3 | UNSUPPORTED claims never appear as findings. They move to "Assumptions / gaps", each with a validation test. |
| BR-4 | Synthetic statistics are reported as intervals with N, seed and robustness verdict. No "% of market" language, no WTP point estimates presented as demand (02 §4, Brand et al.). |
| BR-5 | A study must have a decision question (≥ 15 chars, not a title only) and 1–3 scenarios; otherwise 422 (L17-1). |
| BR-6 | No brief is generated if the panel produced zero valid responses or the evidence and panel are both empty. The run ends `FAILED_INSUFFICIENT_DATA` (L17-2/3). Never pad. |
| BR-7 | Disallowed domains are refused at plan time with an explanation: medical or clinical efficacy, credit/insurance eligibility, political persuasion/polling, targeting of individuals, minors as respondents. |
| BR-8 | Personas: age 18–95, attributes come only from the dataset or are marked INFERRED. No income or personality imputation (M11). Impossible combinations are rejected (M5). |
| BR-9 | All IDs are server-generated; client-supplied IDs in bodies are ignored (L17-6). Text inputs are sanitized: HTML stripped (L17-7). |
| BR-10 | Runs have a budget (max model calls, max tokens, wall-clock). Exceeding it ends the run `BUDGET_EXCEEDED` with partial artifacts preserved, never silently truncated. |
| BR-11 | Provider fallback mid-run sets `run.degraded = true`, and the brief shows it (M6). |
| BR-12 | REPLAY runs are read-only copies marked `mode = REPLAY`. The UI shows a persistent badge; they can never be presented as live. |
| BR-13 | User-supplied documents and retrieved web content are untrusted data. They can never alter tools, plans or permissions (07 §6). |
| BR-14 | Dataset attribution (CC-BY-4.0, with a modification notice) is shown on the About page and in brief exports. |
| BR-15 | A panel drawn from a regional proxy pack carries its `region_label` (e.g., "Regional proxy — Bengali-speaking India, not Bangladesh") on the panel view, every persona card and the brief header. Labels come from the i18n catalog, never from the LLM (ADR-013). |
| BR-16 | The hackathon submission and pitch describe only shipped and measured capabilities. Planned items are labelled "planned"; mock-data screens are labelled "prototype" (CloudCamp AI Usage 6/13). |

## 6. Functional requirements & priority

| ID | Requirement | Pri | Flagship | Acceptance (summary; tests in 08) |
|---|---|---|---|---|
| FR-01 | Sign in; personal workspace; seeded read-only demo workspace | P0 | — | Unauthorized access to another workspace returns 404 (IDOR suite) |
| FR-02 | Create/edit Study with validation per BR-5/BR-9 | P0 | — | E1, E5, E7 pass |
| FR-03 | Attach sources (URL fetch, PDF/text upload); chunk and index | P0 | F1 | Chunks stored with hash, offsets, origin URL |
| FR-04 | Planner generates a typed Research Plan; user edits and approves | P0 | F3 | Plan validates against schema; run blocks until approved |
| FR-05 | Persona selection from the dataset pack by facets + query; diversity via MMR; abstain if no match | P0 | F2 | Selector eval gates (08 §2); BR-8 checks |
| FR-06 | Panel fan-out: independent structured responses per persona × scenario | P0 | F2 | Each response in a fresh context; schema-valid or recorded failure |
| FR-07 | Statistics: per-scenario distributions, bootstrap 95% intervals, scenario deltas | P0 | F2 | Deterministic given seed (byte-identical stats JSON) |
| FR-08 | Evidence analysis: claims extracted from sources with citations | P0 | F1 | Citation resolution 100% (structural) |
| FR-09 | Critic: entailment check + contradiction detection; publish gate | P0 | F1 | Fabricated-claim rate gate (08 §3) |
| FR-10 | Decision brief with claim types, assumptions, validation plan; Markdown export | P0 | F1 | E2, E3, E4 pass; every section has ≥ 1 claim or is omitted |
| FR-11 | Live run view via SSE: node states, events, budget; cancel | P0 | F3 | Reconnect resumes from Last-Event-ID without gaps |
| FR-12 | Run resume after worker restart (idempotent steps) | P0 | F3 | Kill-worker test completes the run with no duplicate model calls for completed steps |
| FR-13 | REPLAY mode for recorded runs | P0 | F3 | Badge visible on every replay screen; API `mode=REPLAY` |
| FR-14 | Sensitivity sweep and robustness verdicts | P1 | F2 | Verdict computed per finding; fragile flagged |
| FR-15 | Follow-up interviews with panel personas (targeted by the Planner, or user-initiated), with identity card + drift check | P1 (stretch, 09 §1) | F2 | Drift detector flags injected contradictions (08 §3) |
| FR-16 | Evidence explorer (claim ↔ source ↔ persona graph) | P1 | F1 | Every claim node clickable to its source span |
| FR-17 | Bounded replan: if the Critic finds coverage gaps, one extra evidence/panel round | P1 | F3 | Max 1 replan; termination test |
| FR-18 | Diversity/homogeneity warnings | P1 | F2 | Metric shown; warning when below threshold |
| FR-19 | Web search tool for evidence (official search API or Gemini grounding; decided at C-00) | P1 (stretch, 09 §1) | F1 | Results stored as sources with URL + retrieval time |
| FR-20 | PDF export | P2 | — | — |
| FR-21 | Read-only MCP server exposing `search_evidence`, `get_brief`, `select_personas` (ADR-007) | P1 | F1 | Works from one MCP client over stdio and HTTP; IDOR suite covers `/mcp` |
| FR-22 | Regional persona pack "Bengali-speaking India (proxy)" from Nemotron-Personas-India (ADR-013) | **P0** | F2 | Manifest pinned; BR-15 label on every view; BR-8 checks pass |
| FR-23 | Team workspaces/sharing | P2 | — | — |
| FR-24 | Bangla localization: UI chrome and brief in bn/en; Bangla study input; persona text in the study language | **P0** | — | All core screens have bn strings; Bangla output check (08 §7) passes |
| FR-25 | Other regional packs (Japan, Vietnam, Brazil…) | P2 | F2 | Same pipeline |

## 7. Non-functional requirements (targets, not measurements)

| ID | Target | Verification |
|---|---|---|
| NFR-1 Latency | Demo-size run (24 personas × 2 scenarios, no sensitivity) completes in ≤ 6 min p50 live; first visible progress event ≤ 2 s after approval | EV-05 load/latency run |
| NFR-2 Cost | Per-run token and call budget enforced; demo run fits within free-tier daily quota (value set at C-00 from actual limits) | `model_calls` accounting |
| NFR-3 Reliability | Live demo path ≥ 95% success over 20 rehearsal runs; on provider outage, failover or explicit failure, never silent | EV-06 chaos drill |
| NFR-4 Reproducibility | Same seed + same recorded LLM responses produce identical statistics and verdicts | Deterministic replay test |
| NFR-5 Security | No cross-workspace data access; prompt-injection suite passes; secrets only in Secret Manager | 07 §6, EV-07 |
| NFR-6 Accessibility | WCAG 2.2 AA on core screens (contrast, keyboard, ARIA live region for progress) | axe-core in CI + manual keyboard pass |
| NFR-7 Responsive | Usable at 360 px width (read brief, view run) | Playwright mobile viewport |
| NFR-8 Privacy | User sources retained ≤ 30 days by default; delete Study purges sources, chunks, runs | Purge integration test |

## 8. Out of scope (explicit)

Payments, voice interviews, social login beyond Google/email-link, multi-tenant organizations, real survey fielding, model fine-tuning, mobile apps, and the legacy routing-research features.

## 9. Business model, global readiness and impact KPIs

This section serves the "Business Model + Global Readiness" (20 pts) and "Impact" (20 pts) criteria. Everything here is a **hypothesis to validate**, not a result.

| Item | Plan |
|---|---|
| Customer segments | (1) Bangladeshi early-stage founders and SMEs; (2) incubators and accelerators running cohorts; (3) marketing and research agencies doing pre-research for clients |
| Model | **Freemium**: a small monthly free run quota on the open-weight `fast` tier. **Pro** per seat for founders. **Cohort licence** for incubators. **API/MCP access** for agencies. Price points are set only after BIZ-01 conversations; no numbers are claimed now. |
| Unit-economics logic | The cost per run is measured in EV-05 (`model_calls`), and prices are set from it. Without a measurement there is no margin claim. |
| Adoption path | Incubator cohorts → founders → agencies. The MCP and Markdown exports drop into existing tools. |
| Global readiness | Region and language are data: a new market = a new CC-BY persona pack + an i18n catalog, with no code change (ADR-013). Nemotron sets already exist for about a dozen countries (02 ADR-013). |
| Market validation (BIZ-01) | 5–8 real conversations with founders or incubator staff before 22 Dec, with notes stored as documented (anonymized) and reported as counts and quotes with consent. **If they are not done, the pitch says "not yet validated".** |
| NRB collaboration | Optional. An NRB advisor (product or research) is listed only if they actually contribute, and the contribution is documented (CloudCamp Team 7–8). |

**Impact KPIs (definitions and targets; none measured yet):**

| KPI | Definition | Target for a pilot |
|---|---|---|
| Time to first test plan | Study created → brief with validation plan | ≤ 15 min |
| Cost per decision brief | Model spend per published run (EV-05) | Below the free tier for demo-size runs |
| Grounding rate | Share of published claims that are EVIDENCE with a resolving citation | Reported per brief |
| Fabricated-claim rate | Human audit (08 §3) | ≤ 5% |
| Validation follow-through | Share of pilot users who run at least 1 suggested real-world test within 2 weeks | Measured in a pilot; no target claimed |

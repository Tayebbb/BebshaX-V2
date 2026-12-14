# SUB-01 AI claims review (Samprity, 14 Dec)

Reviewer: Samprity, the AI-claims reviewer named in the dossier. I checked each row of the [claims ledger](SUB-01-dossier.md#3-claims-ledger-internal--for-sampritys-review) against the repository on 14 Dec. The ledger was written at `48b711d`, and a lot has merged since.

> **Push first.** Rows marked ★ depend on Samprity's commits up to `cd00489`. Those commits exist locally and are **not on `origin/main` yet** (`origin/main` is at `87c7e77`). Claim them only after they are pushed. Otherwise keep the old wording.

## Verdicts

| # | Ledger claim | Verdict | Change the status to |
|---|---|---|---|
| 1 | LangGraph workflow | ✅ Correct | No change |
| 2 | Unit tests, 273 passed | 🔄 Update | **Implemented**: 469 unit tests pass at `cd00489` ★ (all offline FAKE). PostgreSQL integration tests also exist and run in CI |
| 3 | Crash/resume, durable checkpoint | ✅ Correct | No change |
| 4 | Human plan approval | 🔄 Update | Implemented in the agent core **and** in the API (`POST /v1/runs/{id}:approve`). The UI is still Tayeb's work in progress |
| 5 | Model gateway | ✅ Correct | No change |
| 6 | Policy guard, 27/27 | ✅ Correct | No change. Add that the classifier must run on GPT-4o: GPT-4o mini wrongly refused the tutoring study (G8) in one run (`evals/ai08/status.md`) |
| 7 | Planner, 11 schema-valid plans | ✅ Correct | No change. Human rubric still **pending** |
| 8 | Evidence analyst | 🔄 Add | Keep the LIVE result as written (BM25 stand-in, GPT-4o mini). Add: "also runs on the product's PostgreSQL evidence search over an uploaded Source (integration test, FAKE model)" ★, `tests/integration/test_evidence_analyst_postgres.py` |
| 9 | Persona panel | ✅ Correct | No change. Keep the uniform-answers diagnostic |
| 10 | Fact checker, 20/20 | ✅ Correct | No change. The SHA and test set are already given. κ still **pending** |
| 11 | Brief writer, FAKE only | 🔄 Update ★ | **Implemented; evaluated LIVE**: 11/11 golden study variants publish briefs that pass every brief rule (GPT-4o / GPT-4o mini, fixture tools). G1–G7 come from `2026-12-12-45784d6-ai08-LIVE.md`; G8 and G8-bn come from `2026-12-14-7f3450b-ai08-LIVE-focused.md` after the classifier route fix. Two FAST-tier models were used, so say "across two runs" |
| 12 | Robustness sweep | 🔄 Update ★ | **Implemented; evaluated LIVE** on G4 en/bn: verdicts produced, and one bounded extra research round started and stopped (`2026-12-14-02d7c57-ai09-LIVE.md`). The statistics behind it are still a stand-in (ML-05) |
| 13 | Hybrid evidence search | 🔄 Update | **Implemented** (BE-06, Pantha, PR #10): ingestion, full-text search and hybrid RRF code. Full-text search is verified on PostgreSQL. **LIVE embedding verification and the recall score are still open**, so do not claim "hybrid search" as working. Claim "full-text evidence search over uploaded sources" |
| 14 | Dataset-grounded persona selection | ✅ Still planned | No change |
| 15 | Bootstrap statistics | ✅ Still planned | No change |
| 16 | Production citation resolution / publish gate | ✅ Still planned | No change. A read endpoint for one chunk exists (`GET /v1/sources/{id}/chunks/{chunk_id}`), but BE-07 resolution and the gate do not |
| 17 | Embeddings | 🔄 Update | Wired in code (BE-06) for `gemini-embedding-2`, 768-d. **Not verified LIVE**. Keep "planned" in the form |
| 18 | Gemini as LLM | ✅ Correct | Still no recorded Gemini run. Do not write "powered by Gemini" |
| 19 | Ollama | ✅ Correct | Still never run. **Planned** |
| 20 | MCP server | 🔄 Update ★ | **Implemented, not deployed**: read-only MCP server with `search_evidence`, `get_brief` and `select_personas` over stdio and streamable HTTP `/mcp`. It uses the same Firebase auth and workspace scoping, and another workspace's run returns "Not found." (`services/core/bebshax/mcp/`, `tests/integration/test_mcp_server.py`). `select_personas` uses the fixture selector until ML-02. **Not running on staging** |
| 21 | Local stack | ✅ Correct | No change |
| 22 | Job queue + worker | ✅ Correct | No change. The worker still runs FAKE model and fake tools |
| 23 | Staging on Render + Neon | ✅ Correct | No change |
| 24 | HTTP API, only health endpoints | ❌ Outdated | **Implemented** (Pantha, chunks 3–4): Firebase auth, `/v1/me`, studies CRUD, sources (upload/URL/list/delete), runs (create/list/get/approve/cancel/replay), SSE `/v1/runs/{id}/events` |
| 25 | Web app | ✅ Check with Tayeb | Still **prototype with mock data**, unless `tayeb/frontend` has merged |
| 26 | CI, REPLAY, E2E: planned | ❌ Outdated | **Implemented** (Sazid, PR #7): `.github/workflows/ci.yml`, `evals.yml`, `staging-smoke.yml`; REPLAY engine `bebshax/demo/replay.py`; `e2e/` suites (api, chaos, edge, load, security). Sazid should confirm which of these ran green |
| 27 | Market validation | ✅ Correct | Not done |
| 28 | Impact KPIs | ✅ Correct | Not measured |
| 29 | Cost | ✅ Answer | The OpenAI LIVE evaluation runs were **paid API calls** on Samprity's key. Do not write "$0". Render and Neon remain free tier |

## Dossier text that must change with these rows

- **§2.11 Retrieval (RAG).** Replace "Production hybrid search ... planned" with: "Evidence search over uploaded and URL sources with PostgreSQL full-text search is implemented. Hybrid pgvector search is coded but not yet verified with live embeddings." Keep "No graph RAG."
- **§2.11 AI development lifecycle.** CI and the replay engine are on `main` (row 26), so drop "planned" for those. Keep the `[VERIFY]` until Sazid confirms they run green.
- **§2.12 MCP usage.** Change this only after the ★ commits are pushed. Suggested text: "BebshaX includes a read-only MCP server (ADR-007) exposing search_evidence, get_brief and select_personas over stdio and streamable HTTP, behind the same Firebase authentication and workspace scoping as the API. It is tested in the repository but not yet deployed to staging." Claim the server and its transports. Do not claim an MCP client or third-party MCP servers.
- **§4 Phrases to avoid.** Remove "MCP server" from the banned list once pushed. Keep "graph RAG", "hybrid search" and "Nemotron personas" banned.

## Numbers that may be quoted, with their source

| Number | Test set and model | Commit and report |
|---|---|---|
| 20/20 seeded fabrications caught, 15/15 true claims kept | G4 35-claim set, GPT-4o, `critic@4` | `689c48c`, `evals/reports/2026-12-12-689c48c-ai07-LIVE.md` |
| 27/27 policy cases decided as expected | golden policy cases, GPT-4o | `0b7cc43`, `evals/reports/2026-12-12-0b7cc43-ai04-live.md` |
| 11/11 golden study variants publish rule-passing briefs ★ | G1–G8 incl. 3 Bangla, fixture tools, across two runs | `45784d6` + `7f3450b` (see row 11) |
| 3/3 Bangla briefs ≥ 90% Bengali script ★ | G2-bn, G4-bn, G8-bn | same reports |

Every other EV-02 metric is still pending human labels or production services (`evals/reports/2026-12-14-6634bc3-ev02.md` ★). Quote none of them.

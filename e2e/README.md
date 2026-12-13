# e2e/ — E2E, chaos, load and security (owner: Sazid)

Everything here uses public interfaces only (07 §6): the HTTP surface, the job queue, and the agent
core's `ResearchRunner` through `evals/harness`. FAKE mode only in CI; no keys needed.

| Path | Task | What it checks | Runs |
|---|---|---|---|
| `api/` | INF-08 | `/healthz`, `/readyz`, and a FAKE research run through the real Postgres queue + worker | CI `stack` job (compose), `Staging smoke` workflow (health only), `make e2e` |
| `edge/` | EV-04 | E2, E3, E4, E8, E9, E10, E18 at agent level; E1, E5–E7 (API) and E14 (pack build) are listed skips | CI `python` job, `make suites` |
| `chaos/` | EV-06 | kill-worker resume with no duplicate `model_call`, 429/timeout retry and failover, the admin fault flag | CI `python` job, `make suites` |
| `security/` | EV-07 | health endpoints don't leak secrets, CORS, read-only, docs off in prod; IDOR + SSRF scaffolds | CI `python` job, `make suites` |
| `load/run_load.py` | EV-05 | 3 concurrent demo-size runs: first progress ≤ 2 s, wall clock, calls/tokens; API read p95 | `make load`, `Evals (manual)` workflow |

Reports go to `evals/reports/<date>-<sha>-*.md` (`EVAL_REPORT_DIR` overrides). FAKE numbers show
wiring, terminal states and concurrency only. Never quote them as model quality or LIVE latency.

## Run locally

```bash
pip install -r services/core/bebshax/llm/requirements.txt -r evals/requirements.txt \
            -r infra/requirements.core.txt -r infra/requirements.ci.txt
make check          # lint, types, import rules, contracts, edge/chaos/security suites, unit tests
make up && make e2e # backend E2E against the compose stack
make evals-smoke    # EV-01, 3 golden studies
make load           # EV-05 (API_BASE=http://localhost:8000 adds the API read p95)
make demo-seed      # INF-09: record the Bangla demo study (FAKE) + build its REPLAY copy in .demo/
```

## Waiting on other owners

Each item is a skipped test that names its dependency, so the gap stays visible.

- **Runs API + SSE (BE-04/BE-05, Pantha):** the walking skeleton over HTTP (study → run → approve → SSE → brief), REPLAY over HTTP (`POST /v1/runs/{id}:replay` should call `bebshax.demo.ReplayService`), SSE resume, E1/E5/E6/E7, and the FAKE run E2E on staging.
- **OpenAPI + auth (C-01, BE-02):** the EV-07 IDOR matrix (every endpoint × foreign workspace, incl. `/mcp`), token tamper and expiry, rate limits.
- **SSRF-safe fetcher (BE-06):** `security/ssrf_cases.json` runs against `bebshax.evidence.fetch.check_url` as soon as it exists.
- **Persona pack build (ML-01):** E14.
- **Run view (FE-04, Tayeb):** the Playwright browser flow and the REPLAY badge on every screen.

## Findings so far (for the owners)

- **FR-12 resume gap (agents/runner, Samprity):** a worker crash during the first superstep after plan approval (model calls 1–3, while the Evidence Analyst's search runs beside `select_panel`) resumes to the end of the graph with the run stuck in `RUNNING` and no terminal event. Crashes later in the run resume correctly. `chaos/test_chaos.py` marks the two failing points `xfail(strict=True)`, so CI goes red when it is fixed and the mark can come off.
- **Gateway events were not reaching the run stream:** nothing set `RunContext.on_event`, so `model.degraded` (BR-11) was never written to the run's events. Fixed for the job worker in `jobs/handlers.py`. Whoever builds the production worker on Pantha's stores must keep forwarding it.
- **Fault flag event:** the EV-06 fault flag writes a `fault.injected` event (`{kind, calls, actor_id}`). That type is not yet in `contracts/events.schema.json`. The schema accepts unknown types, but this one should be added as a known type (C-02, Samprity).

## Branch protection (INF-01; set it once these checks have run on main)

Settings → Branches → `main`: require a pull request, and require these status checks:
`Lint and format`, `Unit tests, types, import boundaries, suites`, `Contracts (INF-03)`,
`Secret scan (gitleaks)`, `Dependency audit`, `Integration + migrations up/down (Postgres 16 + pgvector)`,
`Eval smoke (EV-01, FAKE, 3 golden studies)`, `Docker build + stack E2E (INF-08)`.
07 §2 also asks for 1 approving review. GitHub doesn't let authors approve their own PRs, so turn
that on only once every PR has a second person to review it.

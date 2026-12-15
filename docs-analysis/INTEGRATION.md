# BebshaX frontend integration

Use the [generated OpenAPI](openapi.yaml), [data and API rules](../docs/DATA_AND_API.md), [system map](SYSTEM_MAP.md), and [resource ID ADR](../docs/adr/0001-prefixed-resource-ids.md) as the handoff set. The OpenAPI is the current frontend contract. The deployed service team should confirm the wire assumptions below before cutting over.

## Switch adapters

Use Node.js 24.12 or later. From the repository root run `npm --prefix apps/web ci`. Copy `apps/web/.env.example` to `apps/web/.env.local` if a local file is preferred. Restart Vite after changing the environment or rebuild the deployed frontend.

| Environment variable | Mock | Live |
| --- | --- | --- |
| `VITE_API_MODE` | `mock` | `live` |
| `VITE_API_BASE_URL` | Empty | Absolute service root, such as `https://api.staging.example.com`. The client adds `/v1` where required. |
| `VITE_FIREBASE_API_KEY` | Empty | Firebase Web API key |
| `VITE_FIREBASE_AUTH_DOMAIN` | Empty | Firebase auth domain |
| `VITE_FIREBASE_PROJECT_ID` | Empty | Firebase project ID |
| `VITE_FIREBASE_APP_ID` | Empty | Firebase web app ID |

The Vite values are public build configuration. Keep backend credentials and test bearer tokens out of Vite variables and committed files. Enable Google in Firebase Auth and authorize the deployed frontend domain. Firebase ID token `sub` must correspond to `/v1/me.user.firebase_uid`. The signed-in workspace list drives all role and write UI. The API must independently enforce ownership, Demo read-only behavior, and cross-workspace 404s.

```diff
-VITE_API_MODE=mock
-VITE_API_BASE_URL=
-VITE_FIREBASE_API_KEY=
-VITE_FIREBASE_AUTH_DOMAIN=
-VITE_FIREBASE_PROJECT_ID=
-VITE_FIREBASE_APP_ID=
+VITE_API_MODE=live
+VITE_API_BASE_URL=https://api.staging.example.com
+VITE_FIREBASE_API_KEY=<Firebase web API key>
+VITE_FIREBASE_AUTH_DOMAIN=<Firebase auth domain>
+VITE_FIREBASE_PROJECT_ID=<Firebase project ID>
+VITE_FIREBASE_APP_ID=<Firebase web app ID>
```

Run `npm --prefix apps/web run dev -- --host 127.0.0.1` with either configuration. In mock mode use `/studies?role=founder`. In live mode use the Google sign-in control on the public page, then open Studies. The adapter selection sits in `createApiClient`, below the shared session and Query provider. The environment-switch test checks that the mock branch uses its fixture and the live branch sends authenticated HTTP to the configured origin.

The browser comparison ran both configurations against the same component sources. The live comparison received distinct data from an intercepted HTTP fixture after restoring a local Firebase test session. The public Landing example used a fictional-example label, and the live Study screen had no Prototype data disclosure. The protected signed-out screen offered Google sign-in. [Mock browser capture](../handoffs/screens/phase10/mock-320.png) · [Live-mode HTTP fixture capture](../handoffs/screens/phase10/live-http-fixture-320.png)

## Endpoint checklist

Use RFC 3339 times, typed resource IDs, snake_case JSON and the status codes below. Except for the probes, enforce a Firebase bearer token. Cursor pages return `{items, next_cursor}` with null on the last page. Bind an opaque cursor to its ordering and filters. Implement the [error envelope](openapi.yaml), including stable codes, request IDs, validation details, and `Retry-After` for rate limiting. Expose `X-Request-ID` and `Retry-After` through CORS, and allow the frontend origin and the `Authorization`, `Content-Type`, `If-Match`, `Idempotency-Key`, and `Last-Event-ID` request headers.

| Ref | Method and path | Success | Backend behavior to verify |
| --- | --- | --- | --- |
| E01 | `GET /v1/me` | 200 | Resolve the Firebase principal and accessible workspaces. |
| E02 | `GET /v1/workspaces/{ws}/studies` | 200 | Apply `search`, latest-Run `status`, `lang`, and `sort` before paginating; include latest Run summary. |
| E03 | `POST /v1/workspaces/{ws}/studies` | 201 | Create the owned Study, market facets, locale, and one to three ordered Scenarios. |
| E04 | `GET /v1/studies/{id}` | 200 | Return Study, version, and Scenario identities and positions. |
| E05 | `PATCH /v1/studies/{id}` | 200 | Check numeric `If-Match`, preserve supplied Scenario IDs and increment version; stale writes return 409. |
| E06 | `DELETE /v1/studies/{id}` | 204 | Check `If-Match` and apply the documented cascade. |
| E07 | `POST /v1/studies/{id}/sources` | 202 | Accept a JSON URL or multipart `file`, return the async Source and validate input/size. |
| E08 | `GET /v1/studies/{id}/sources` | 200 | Page Source metadata and readiness, including failed ingestion. |
| E09 | `DELETE /v1/sources/{id}` | 204 | Remove the owned Source under the applicable retention policy. |
| E10 | `GET /v1/sources/{id}/chunks/{chunk_id}` | 200 | Resolve the scoped Chunk, exact text, and stored offsets. |
| E11 | `POST /v1/studies/{id}/runs` | 202 | Require UUID `Idempotency-Key`, snapshot the Study, respect per-workspace active-Run uniqueness and quotas. |
| E12 | `GET /v1/studies/{id}/runs` | 200 | Page Run summaries; the edit screen uses these to detect an active Run. |
| E13 | `GET /v1/runs/{id}` | 200 | Return status, plan and version, budget, usage, node states, modes, failure, and `last_seq`. |
| E14 | `POST /v1/runs/{id}:approve` | 202 | Require idempotency and the reviewed `plan_version`, validate the plan and queue the approved Run. |
| E15 | `POST /v1/runs/{id}:cancel` | 202 | Require idempotency, accept cancellation on eligible Runs and emit the terminal outcome. |
| E16 | `POST /v1/runs/{id}:replay` | 201 | Require idempotency, create a REPLAY Run with immutable origin and resolved references. |
| E17 | `GET /v1/runs/{id}/events` | 200 or terminal 204 | Return `text/event-stream`; use ordered events, matching frame and envelope IDs, heartbeat, and resumable cursors. |
| E18 | `GET /v1/runs/{id}/brief` | 200 | Serve an immutable verified Brief; return 404 before publication. |
| E19 | `GET /v1/runs/{id}/brief.md` | 200 | Serve `text/markdown` with provenance and simulation disclosures. |
| E20 | `GET /v1/runs/{id}/claims` | 200 | Page typed, filtered claims and include verification and robustness states. |
| E21 | `GET /v1/claims/{id}` | 200 | Include resolved citation targets with exact provenance; return null for unavailable targets. |
| E22 | `GET /v1/runs/{id}/panel` | 200 | Page members and support filtering by `persona_id`; return field provenance and a pack fingerprint. |
| E23 | `GET /v1/runs/{id}/panel/stats` | 200 | Return seeded intervals, valid/invalid counts, and robustness; use the documented empty pre-availability projection. |
| E24 | `GET /v1/runs/{id}/panel/responses` | 200 | Page recorded responses and support persona, Scenario, and Variant filters. |
| E25 | `POST /v1/runs/{id}/personas/{pid}/interviews` | 201 | Create an Interview in a writable, published original Run. |
| E26 | `POST /v1/interviews/{iid}/turns` | 201 | Append a bounded turn and return the generated response with drift and provenance data. |
| E27 | `GET /v1/about` | 200 | Honor `lang`; supply a localized pack manifest for attribution. The public About page is static. |
| E28 | `GET /healthz` | 200 | Public liveness returns `{status:"ok"}`. |
| E29 | `GET /readyz` | 200 | Public readiness returns status and boolean `db`, `persona_pack`, and `migration_head` checks. |

The HTTP client enforces the listed success codes and validates payloads. SSE starts after the snapshot's `last_seq`; a valid `Last-Event-ID` takes precedence over `after_seq`. Send `id: run_<id>:<seq>` with a matching JSON event, flush heartbeats to keep the connection open, and resume after the last applied event without gaps. A terminal event completes the subscription. Run execution and publication occur after plan approval and verification.

## Contract tests

From `apps/web` run `npm run test:contract`. The same three behavioral tests run against MockAdapter and the HttpAdapter on MSW. The MSW fixture derives path matching, methods, request parts, response types, and statuses from the operation registry and uses the same domain fixtures. A separate assertion checks that all 29 operations were observed at the wire boundary. This validates the client transport and shared contract wiring; the real-backend run tests the independently implemented service.

From `apps/web`, use a fresh test-user Firebase ID token and a disposable owned PERSONAL workspace on a staging backend that can complete the TXT-to-Brief workflow. The test creates and deletes named Study fixtures and exercises Runs, replay, and Interview writes. Its cleanup targets only records created by the suite.

```powershell
$env:BEBSHAX_CONTRACT_BASE_URL = 'https://api.staging.example.com'
$env:BEBSHAX_CONTRACT_WORKSPACE_ID = 'ws_YourDisposableWorkspace'
$env:BEBSHAX_CONTRACT_TOKEN = Read-Host -MaskInput 'Fresh Firebase ID token'
npm run test:contract:live
Remove-Item Env:BEBSHAX_CONTRACT_TOKEN
```

The live command requires all three variables and checks that the token owns the workspace before creating fixtures. Prepare the deployed service to publish at least one Evidence claim linked to the test's uploaded operating note. A policy refusal, missing Citation, terminal failure, missing Interview capability, or wire mismatch will fail the corresponding check. The timeout is bounded in the suite. All three live-command checks passed over HTTP against a local fixture. Verification against a deployed service and real Firebase sign-in requires staging access.

## Assumptions to resolve before cutover

- **Identity and Demo.** Confirm Firebase project and domain configuration, Google availability, signed-in Demo membership, and intended Visitor and Judge entry. Confirm the scope and retention behavior after auth changes. [A-010, A-013, A-016](ASSUMPTIONS.md)
- **Study and Source.** Confirm Study list filters and sorting, numeric version headers, stable Scenario IDs, multipart field name, upload limits and accepted types, source retry/readiness, deduplication, retention and revoked Citation targets. [A-005 through A-007, A-022, A-024](ASSUMPTIONS.md)
- **Run lifecycle.** Confirm reviewed versus resulting plan version, approval/cancellation eligibility, idempotency retention and collision semantics, budgets and quotas, keepalive and proxy buffering, replay timing, and expiry for an unattended plan. [A-007, A-012, A-017, A-018, A-023](ASSUMPTIONS.md)
- **Claims, stats and pack.** Confirm exact offsets, response and statistic shapes, pre-availability reads, immutable Brief links after Source deletion, and historical pack fingerprint lookup. Approve the real pack license and proxy language before rollout. [A-008, A-009, A-015, A-020, A-025, A-026](ASSUMPTIONS.md)
- **Deferred surface.** Confirm whether Interview start/send ships in the product and how saved transcripts are read. Define a draft-plan estimate, source-wide document view, and PDF export contract if those interfaces are needed. [Coverage and documented gaps](COVERAGE.md)

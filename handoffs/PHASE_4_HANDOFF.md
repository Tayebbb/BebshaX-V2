# Phase 4 handoff: Cross-cutting integration
Status: COMPLETE

## What was built (files and folders, one line each)

- `apps/web/src/session/` binds Firebase or mock authentication to `/v1/me`, verifies principal identity, derives access and scopes the QueryClient.
- `apps/web/src/api/http-adapter.ts`, `errors.ts` and `write-policy.ts` validate transport data, normalize failures, refresh rejected bearer tokens and enforce known workspace write permissions.
- `apps/web/src/api/progress.ts` and `run-actions.ts` integrate the Run snapshot with resumable SSE and versioned, idempotent actions.
- `apps/web/src/api/mock/` restores tab-scoped mock records and pending work across reload, and supplies development-only error triggers.
- `apps/web/src/components/integration.tsx` provides guards, normalized error views, account controls, the global prototype indicator and the development inspector.
- `apps/web/src/App.tsx`, `pages.tsx` and `run-pages.tsx` connect protected Studies, plan, Run, Evidence and Brief views to validated data.
- `apps/web/src/integration-messages.ts` supplies EN and Bangla status, event, auth, error and inspector copy.
- `apps/web/src/session/integration.test.tsx` exercises permission denial, authentication refresh, resume after reload, timeouts and invalid response handling.

## Key decisions and why

- `useRole(): { role, setRole }` is unchanged. The existing role picker controls a mock principal. In live mode Firebase identifies the user, `GET /v1/me` establishes access, and the setter cannot simulate another role.
- The Firebase SDK is loaded on demand in live mode for browser session persistence, token refresh, Google sign-in and logout. Its token helpers handle ordinary expiry. The adapter forces one refresh for a validated 401 while preserving idempotency headers on resend. [Firebase Auth JavaScript reference](https://firebase.google.com/docs/reference/js/auth.auth)
- Each principal transition aborts outstanding protected operations and clears query, mutation and inspector state. Use the real user and Workspace records for permissions. The HTTP adapter blocks known Demo writes. Unresolved resource scope is decided by the API, preserving cross-workspace 404.
- Progress uses the documented authenticated SSE endpoint. Reload starts at a fresh snapshot, reconnect resumes after the last received ID, and duplicate frames and unfamiliar v1 event types cannot mutate the view. The existing replay action opens a recording at sequence zero.
- The UI waits for validated results and server-confirmed Run state. Run actions reuse a UUID per user intent across transient retries and ambiguous responses. Study edits and other non-keyed calls retain their documented contracts and have no optimistic cache writes.

## Assumptions added (also logged in ASSUMPTIONS.md)

- A-016 covers the Google popup, role derivation, rejected-bearer refresh and workspace prechecks.
- A-017 covers tab-scoped mock checkpoints, reload and replay anchors, and UI eligibility for restarting a failed Run.
- A-018 covers transport deadlines, SSE inactivity and local error codes.
- A-019 covers inspector and fault toggles, request IDs and captured diagnostic metadata.

## Deviations from GUIDELINE.md, docs or Figma (and why)

- The checkout has no root `CLAUDE.md`. Used the supplied protocol and the repository's `AGENTS.md` and `AGENTS.override.md`.
- Live Google sign-in needs an enabled Google provider and an authorized app domain. Firebase provider enablement was unresolved in Phase 1. The Phase 4 client wires the Google route and retains Firebase's real credential flow.
- The progress test verifies SSE on reload, following Data and API's snapshot-and-stream contract.

## Changes to earlier work

- Replaced the Phase 2 sample Study row, static role stub and unconditional prototype chips with session- and API-backed equivalents. Kept the public role hook signature, shell conventions and token catalog.
- Extended the Phase 3 HTTP adapter with response validation errors, diagnostics, request deadlines, token refresh and permission prechecks. `ApiError` remains an alias for `AppError` for existing imports.
- Added tab-scoped persistence around the Phase 3 mock lifecycle and Source ingestion. The previously documented fixture IDs and HTTP paths are retained.

## How to run and verify (exact commands, routes, env vars)

- With Node.js 24.12 or later, run `npm ci` in `apps/web`. Copy `.env.example` to `.env.local`.
- For mock mode, set `VITE_API_MODE=mock` and run `npm run dev -- --host 127.0.0.1`. Open `/studies?role=founder` and select **Create plan**. Approve, cancel or reload while the Run advances. Use `/studies?role=judge` to verify read-only access and `/studies?role=visitor` to verify the guard.
- For live mode set `VITE_API_MODE=live`, `VITE_API_BASE_URL` to the API service root before `/v1`, and set `VITE_FIREBASE_API_KEY`, `VITE_FIREBASE_AUTH_DOMAIN`, `VITE_FIREBASE_PROJECT_ID` and `VITE_FIREBASE_APP_ID` to the Firebase web configuration. Open `/studies` and sign in through Google.
- Run `npm run typecheck`, `npm run lint`, `npm test`, `npm run build` and `npm run contract:openapi -- --check` from `apps/web`. From the repo root run `python contracts/validate.py` and `uvx --from openapi-spec-validator openapi-spec-validator docs-analysis/openapi.yaml`.
- Use `?apiInspector=1` when opening a development URL, for example `/studies?role=founder&apiInspector=1`. The browser's disclosure summary collapses the inspector. Omit the toggle on the next page load to hide it. Production builds ignore the switch.

## Known issues and open questions for the human

- The repository has no usable Firebase and service configuration for a deployed sign-in smoke test. The browser verified the live signed-out guard and the transport tests exercised refresh, authorization and SSE with injected HTTP responses.
- UI entry points are the existing public and Study/Run integration routes. Full Study editing, plan editing and Persona/Interview views remain for their feature phases. The API interfaces for those operations are available.
- The live service must expose `X-Request-ID` through CORS if successful response IDs should appear in the browser inspector. Failure IDs remain available from the structured error body.

## What the next phase must know (APIs, names, conventions, gotchas)

**Guards and session**

- `SessionProvider({ runtime, children })` mounts and scopes the Phase 3 `ApiProvider`. `useSession()` supplies mode, status, validated `me`, selected Workspace, `canWrite(workspaceId?)`, selection, sign-in, sign-out and session retry.
- `RequireSession({ children })` guards app content and displays loading, sign-in, workspace or error states. `RequireWorkspaceWrite({ workspaceId?, children, fallback? })` guards write controls against the resource Workspace.
- `IntegrationStatus` reads the active adapter and shows the global prototype disclosure. Keep API content behind the appropriate guards and use `useRole()` only for presentation or the mock role picker.

**Errors and progress**

- `AppError` exposes `code`, `status`, `details`, `requestId`, `retryAfterSeconds` and the compatible server envelope. Server codes agree with the OpenAPI model. Browser-only codes are `TIMEOUT`, `OFFLINE`, `NETWORK`, `CONTRACT_VIOLATION` and `AUTH_FAILED`.
- `RequestFailure({ error, retry?, retryLabel? })` renders localized messages and the request ID. Contract diagnostics contain only issue paths/codes and transport metadata. Use `asAppError` at feature error boundaries.
- `useRunProgress(runId, { enabled?, replay? })` returns `snapshot`, a reduced `view`, `streamError`, `streaming` and `retry`. Keep a stable mounted hook for each Run. `useRunActions()` exposes guarded `start`, `approve`, `cancel` and `replay` methods plus pending/error state. Version conflicts require a fresh read.

**Mock error triggers**

Use `/studies?role=founder&apiInspector=1&apiError=<CODE>` in development. For a different hook, add `apiOperation=<operationId>`; for example `/runs/run_PersonalEN?role=founder&apiInspector=1&apiOperation=getRun&apiError=TIMEOUT`. Remove the fault query parameter and reload for recovery. The default operation is `listStudies`.

| Codes accepted by the fault parameter | State to verify |
| --- | --- |
| `UNAUTHENTICATED`, `READ_ONLY_WORKSPACE`, `NOT_FOUND` | Session or permission failure. The natural equivalents are Visitor, a Judge write to Demo, and a Judge direct link to `/runs/run_PersonalEN`. |
| `VERSION_CONFLICT`, `INVALID_STATE`, `ACTIVE_RUN_EXISTS` | Stale version, unavailable transition, or an existing active Run. An actual second create in the same mock Workspace exercises the last case. |
| `PAYLOAD_TOO_LARGE`, `VALIDATION_FAILED`, `POLICY_REFUSED`, `SOURCE_FETCH_BLOCKED` | Upload size, form validation, policy and rejected Source states. |
| `RATE_LIMITED`, `INTERNAL`, `UNAVAILABLE` | Retryable transport and service cases. The rate fixture provides a two-second retry hint. |
| `TIMEOUT`, `OFFLINE`, `NETWORK`, `AUTH_FAILED`, `CONTRACT_VIOLATION` | Browser deadline, offline, interrupted connection, identity provider failure and invalid server shape. |
| `/runs/run_DemoBudget?role=judge` | Actual seeded budget-exhausted and degraded Run. `createMockAdapter({ terminalFailure })` supports controlled validation, model-output, provider, insufficient-data and internal Run failure tests. |

## Verification results (build/lint/typecheck/tests, screenshots path)

- Typecheck, lint, production build, OpenAPI drift check and OpenAPI validation passed. Vitest passed 20 tests and the Python validator passed all 153 golden events and the agent/tool fixtures.
- Browser smoke tests covered Judge permissions, Founder approval and publication across reload, a Bangla contract error with inspector details, and the live signed-out route without mock data.
- Browser verification used visible state and accessibility output. No screenshot artifact was produced.

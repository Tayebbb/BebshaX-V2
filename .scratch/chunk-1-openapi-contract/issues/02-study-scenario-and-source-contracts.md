# 02: Study, Scenario, and Source ingestion contracts

**What to build:** Add complete Workspace-scoped Study and Scenario management (`lang`, `persona_pack`, one to three Scenarios, optimistic concurrency, and post-run immutability guards) together with URL and multipart file Source ingestion and Source Chunk retrieval so clients and backend handlers share an exact, example-backed contract for Study setup and evidence attachment.

**Blocked by:** 01: Contract foundation, linting ruleset, and identity/health endpoints

**Status:** resolved

- [x] Workspace-scoped Study list (`GET /v1/workspaces/{ws}/studies`), create (`POST`), detail (`GET /v1/studies/{id}`), update (`PATCH` with `If-Match`), and cascade delete (`DELETE`) contracts are defined, including `lang` (`en`/`bn`) and `persona_pack` (`usa`/`bn_in_proxy`) with defaults and `409 INVALID_STATE` guards when mutating locked fields or Studies with active Runs.
- [x] `StudyPatch` supports partial updates for Study fields and full replacement of Scenarios only before any Run exists on the Study.
- [x] Source ingestion (`POST /v1/studies/{id}/sources` supporting both JSON URL submissions and multipart file uploads up to 10 MB for pdf/txt/md), paginated Source listing (`GET /v1/studies/{id}/sources`), Source deletion (`DELETE /v1/sources/{id}`), and Source Chunk retrieval (`GET /v1/sources/{id}/chunks/{chunk_id}`) are specified with normal and error examples (`413`, `422 SOURCE_FETCH_BLOCKED`, `403`, `404`, `409`).
- [x] Spectral lint passes with zero errors and TypeScript/MSW code generation succeeds cleanly after these additions.

## Comments

- Implemented in `contracts/openapi.yaml` (`e9d385b`, merged via `8f7612a` on branch `contracts/c-01-openapi`).

# 01: Contract foundation, linting ruleset, and identity/health endpoints

**What to build:** Establish a valid, lint-clean OpenAPI 3.1.0 contract foundation with bearer authentication, the standard error envelope, cursor pagination, `ETag`/`If-Match` and `Idempotency-Key` header rules, type-prefixed resource identifier patterns, and complete endpoint contracts (with normal and error examples) for current user and Workspace discovery, service/attribution metadata, liveness, and readiness.

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

- [ ] OpenAPI 3.1.0 specification defines bearer JWT security, the standard error envelope across all documented HTTP error codes, cursor pagination envelope, optimistic concurrency (`ETag` / `If-Match`), `Idempotency-Key`, `Retry-After`, and type-prefixed resource ID formats matching the existing event and agent contracts.
- [ ] Identity (`GET /v1/me` returning user and `PERSONAL`/`DEMO` Workspaces without `slug`), metadata (`GET /v1/about`), and unauthenticated health (`GET /healthz`, `GET /readyz`) endpoints are specified with normal and error response examples.
- [ ] Spectral OpenAPI ruleset is present and Spectral lint passes with zero errors.
- [ ] TypeScript type generation from the OpenAPI document succeeds cleanly via CLI with zero unresolved references.

# 01: Sign in and open a personal Workspace

**What to build:** A signed-in user opens their personal Workspace through `GET /v1/me`. The first successful request provisions the User and Workspace, and later requests return the same IDs with the current profile. See the [Chunk 3 spec](../spec.md).

**Blocked by:** None (can start immediately)

**Status:** resolved

**Task:** BE-02 · **Reviewer:** Sazid

- [x] The deployed Core entry point serves `/v1/me` and keeps health routes public. Valid Firebase credentials are verified for signature, issuer, audience, expiry, and a usable email claim.
- [x] Missing, expired, tampered, wrong-project, or otherwise invalid credentials return `401 UNAUTHENTICATED`. Verifier unavailability returns `503 UNAVAILABLE`. Both use the standard error envelope and a request ID.
- [x] Concurrent first calls and repeat calls return the same User and personal Workspace IDs and leave exactly one of each. Provisioning commits as one transaction.
- [x] A changed email or display name updates the profile without changing either ID. An absent or blank display name uses the bounded email local part. The personal Workspace has `read_only: false`.

## Comments

Resolved on integration branch pantha/chunk-3 (commit 8cc3442fe418e115d2c8b37fe8f92b063b8e3a2d). Unit tests (336 passed) and contract checks passed; PostgreSQL integration tests require Docker/Postgres in CI.

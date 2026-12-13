# 01: Sign in and open a personal Workspace

**What to build:** A signed-in user opens their personal Workspace through `GET /v1/me`. The first successful request provisions the User and Workspace, and later requests return the same IDs with the current profile. See the [Chunk 3 spec](../spec.md).

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

**Task:** BE-02 · **Reviewer:** Sazid

- [ ] The deployed Core entry point serves `/v1/me` and keeps health routes public. Valid Firebase credentials are verified for signature, issuer, audience, expiry, and a usable email claim.
- [ ] Missing, expired, tampered, wrong-project, or otherwise invalid credentials return `401 UNAUTHENTICATED`. Verifier unavailability returns `503 UNAVAILABLE`. Both use the standard error envelope and a request ID.
- [ ] Concurrent first calls and repeat calls return the same User and personal Workspace IDs and leave exactly one of each. Provisioning commits as one transaction.
- [ ] A changed email or display name updates the profile without changing either ID. An absent or blank display name uses the bounded email local part. The personal Workspace has `read_only: false`.

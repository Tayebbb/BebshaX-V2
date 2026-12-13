# 03: Create and browse Studies

**What to build:** A signed-in user can create a Study with Scenarios, open its detail, and page through the Studies they can access. A first-time signed-in visitor can also open a DEMO Study directly. See the [Chunk 3 spec](../spec.md).

**Blocked by:** [02: Discover the shared DEMO Workspace](02-discover-the-shared-demo-workspace.md)

**Status:** ready-for-agent

**Task:** BE-03 · **Reviewer:** Tayeb

- [ ] Study and Scenario creation is atomic. The response returns `201`, version 1, and its `ETag`. Detail returns ordered Scenarios, the current version and `ETag`, and Run indicators derived for that Study.
- [ ] BR-5 and BR-9 apply after HTML stripping and trimming. E1 rejects title-only or too-short questions. E5 rejects invalid Scenario counts and case-insensitive duplicate labels. E6 ignores submitted Study and Scenario IDs while other undeclared fields still fail. E7 verifies cleaned plain text and preserves Bangla.
- [ ] Study inputs follow the contract for language, Persona Pack defaults, and MarketFacets, including age-range ordering. Study list responses include Scenario counts and latest Run statuses.
- [ ] Studies page by descending creation time and ID with limits 1–100, default 20. Test tied timestamps, end-of-list cursors, and `422 VALIDATION_FAILED` for malformed or wrong-Workspace cursors.
- [ ] Own and DEMO reads work through the HTTP routes, including DEMO detail before `/v1/me`. Missing and foreign IDs return the same `404`. DEMO create returns `403 READ_ONLY_WORKSPACE` before field validation and writes nothing.
- [ ] Document the ignored ID fields and list validation responses in OpenAPI. Verify the contract lint and frontend TypeScript and MSW generation.

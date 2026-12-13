# 02: Discover the shared DEMO Workspace

**What to build:** Signed-in users discover the same read-only DEMO Workspace through `/v1/me`. The shared access rules allow a first-time visitor to read DEMO resources and protect personal Workspaces from other users. See the [Chunk 3 spec](../spec.md).

**Blocked by:** [01: Sign in and open a personal Workspace](01-sign-in-and-open-a-personal-workspace.md)

**Status:** ready-for-agent

**Task:** BE-02 · **Reviewer:** Sazid

- [ ] The environment bootstrap creates one ownerless DEMO Workspace. Repeating it preserves the Workspace ID. Two signed-in users see that same ID with `read_only: true`.
- [ ] Workspace access allows a verified Firebase identity with no local User row to read DEMO and returns `403 READ_ONLY_WORKSPACE` for DEMO mutations without provisioning anything.
- [ ] Own personal Workspace access succeeds. Foreign and missing Workspaces return the same `404 NOT_FOUND` response shape. Resolve access in the database query before binding scoped operations.
- [ ] Coordinate Firebase configuration and DEMO bootstrap with Sazid. INF-09 uses the shared Workspace when it seeds demo content.

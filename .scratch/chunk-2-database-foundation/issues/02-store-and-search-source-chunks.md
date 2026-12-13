# 02: Store and search Source Chunks

**Status:** resolved

**Blocked by:** [01: Persist a Study in an isolated Workspace](01-persist-study-in-isolated-workspace.md)

**What to build:** A scoped caller can attach a Source to a Study, persist its Chunks, and find them with the baseline full-text configuration. Deleting the Source removes its Chunks. See the [BE-01 spec](../spec.md).

- [x] Extend `0001_baseline` and its models with Sources and Source Chunks. Persist Source failure details, allow pending Sources without a content hash, and enforce uniqueness for available hashes within each Study.
- [x] Enforce Workspace ownership, unique zero-based Chunk ordinals within each Source, and valid Unicode code-point offset ranges with an inclusive start and exclusive end.
- [x] Generate the stored search vector with `simple` and create its GIN index. Verify English and Bangla lookups with the same configuration and cover a Bangla offset fixture.
- [x] Verify that deleting a Source removes its Chunks. Keep extraction and the production search service in BE-06.

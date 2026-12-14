# 06: Expire Sources after 30 days

**What to build:** A Study's Sources expire 30 days after attachment. Their evidence is removed while published Briefs, Claims, and Citation target metadata remain available. See the [Chunk 5 spec](../spec.md).

**Blocked by:** [04: Recover interrupted ingestion](04-recover-interrupted-ingestion.md), [05: Search a Run's pinned Sources with full-text search](05-search-a-runs-pinned-sources-with-full-text-search.md)

**Status:** resolved

- [x] Verify the 30-day boundary from `Source.created_at` for pending, ready, and failed Sources. A pinned Source stops appearing in search at expiry, including when its Run is active.
- [x] Purge expired Sources, Source Chunks, remaining staged bytes, and ingestion requests. A repeat purge is safe, and a delayed job cannot recreate purged evidence. Verify both orderings of expiry racing ingestion.
- [x] Preserve pinned IDs in the Study Snapshot and retain the published Brief, Claims, and Citation target metadata. Verify the evidence target is gone and the Citation is unresolved under ADR 0002 using the existing persistence seam.

## Comments

The worker now purges Sources at the 30-day cutoff. PostgreSQL tests cover pending, ready, and failed Sources, search from an active Run, both ingestion orderings, repeat purge, and unresolved Citation targets with preserved published artifacts.

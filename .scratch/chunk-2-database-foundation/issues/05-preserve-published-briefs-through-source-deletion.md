# 05: Preserve published Briefs through Source deletion

**Status:** ready-for-human

**Blocked by:** [02: Store and search Source Chunks](02-store-and-search-source-chunks.md), [04: Persist Panel results and Model Calls](04-persist-panel-results-and-model-calls.md)

**What to build:** Persist published Briefs with Claims, Citations, and Contradictions. Deleting a Source removes its Chunks and leaves the published result and Citation target IDs available. Deleting the Study purges the application records it owns. Verify and hand off the complete baseline. See the [BE-01 spec](../spec.md).

- [x] Complete `0001_baseline` and its models with Claims, Citations, Contradictions, and Briefs. Keep one Brief per Run and enforce that both Claims in a Contradiction belong to that Run.
- [x] Verify that a Citation can retain its target ID and offsets after Source deletion and that the original Claim and Brief survive. Keep evidence quotes out of durable Citation storage. BE-07 owns the Publish Gate and the unresolved Citation response.
- [x] Verify Study deletion across the full application graph, including idempotency responses.
- [x] Run upgrade, head verification, downgrade, and re-upgrade on disposable PostgreSQL, first on an empty database and then with queue migrations and a sample job already present. Verify metadata agreement, preservation of the sample job and queue migration records, and no application autogenerate drift.
- [ ] Record the PostgreSQL and queue regression test results and obtain Sazid’s baseline review. The vector follow-up can land separately.


## Comments

The baseline passed on disposable PostgreSQL 16.2 with Python 3.12. The empty and
queue-populated runs upgraded to `0001_baseline`, checked the database revision
and autogenerate output, downgraded to base, and re-upgraded. The sample job and
both queue migration records survived each step.

`python -m pytest -q services/core/tests/integration services/core/tests/unit`
passed 286 tests, including the existing queue suite. The local run used a
disposable PostgreSQL server directly because Docker was unavailable. The
existing `make test-integration` target includes the application tests.
Sazid's review is pending.

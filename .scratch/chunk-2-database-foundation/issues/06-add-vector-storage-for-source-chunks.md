# 06: Add vector storage for Source Chunks

**Status:** ready-for-human

**Blocked by:** [05: Preserve published Briefs through Source deletion](05-preserve-published-briefs-through-source-deletion.md).

**What to build:** Add vector storage to the existing Source Chunk schema so the retrieval service can store embeddings with the confirmed dimensions. Fresh installations and upgrades from the baseline reach the same schema. See the [BE-01 spec](../spec.md).

- [x] Use `gemini-embedding-2` with 768 output dimensions, as specified for this implementation.
- [x] Add a separate reversible revision after `0001_baseline`. Enable `vector`, add a nullable `vector(D)` embedding column with the confirmed dimension fixed in the revision, and create a cosine HNSW index. Match the SQLAlchemy model to the revision.
- [x] Verify the resulting schema on a fresh database and on a disposable baseline database with existing Chunks. Existing Chunks retain their content and have null embeddings. A correctly sized embedding can be inserted, and a wrong-sized embedding is rejected.
- [x] Verify that downgrade and re-upgrade preserve the Chunks and restore the same vector schema.
- [ ] Record Sazid’s review, CI, and merge evidence. BE-06 owns embedding generation and hybrid retrieval.

## Comments

The full core suite passed 288 tests on disposable PostgreSQL 16.2 with
pgvector 0.6.2 and Python 3.12.16. The vector tests verified fresh installation,
upgrading with existing Chunks, dimension enforcement, the cosine HNSW index,
and preservation of Chunks on downgrade and re-upgrade. Alembic reported no
application schema drift at head. The run included the existing queue suite.

`python -m pytest -q -p no:cacheprovider services/core/tests/integration services/core/tests/unit`

Sazid’s review, CI, and merge evidence are pending.

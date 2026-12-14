# BE-06 evidence retrieval benchmark

This fixture consists of 24 synthetic field notes and 20 hand-labeled queries, with ten English and ten Bangla queries. The notes cover ten business decisions, with two relevant Source Chunks per decision and four nearby distractors. A query can match relevant evidence in either language. The labels cover passages that directly answer the query or describe the same outcome and context. Review the passages and judgments in [corpus.jsonl](corpus.jsonl) and [queries.jsonl](queries.jsonl).

The benchmark uploads each note as a text Source and chunks it with the application worker. Each note must produce exactly one Source Chunk with the checked-in text. It starts one Run after all 24 Sources are ready and checks the Run pins. Stable Source Chunk IDs make the production tie-break reproducible. The `source.embed` worker indexes the chunks before both searches run against those same pins. Both rankings use `PostgresEvidenceSearch` with `k = 8`. The full-text search uses PostgreSQL's `simple` configuration. The hybrid run must report actual hybrid ranking for every query. An unindexed chunk or any fallback invalidates the run.

Recall@8 is the number of distinct relevant judgments found in the first eight results divided by the number of relevant judgments for that query. The report includes each query's ranking path, ranked Source Chunk labels and recall@8, the mean of the 20 query recalls for each search, and hybrid minus full-text. It includes a SHA-256 fingerprint of the corpus bytes, a null byte, and the query bytes.

## Run using controlled embeddings

Install the Core development dependencies and use a PostgreSQL 16 server with pgvector, such as the `postgres` service from [compose.yaml](../../compose.yaml). Supply a `DATABASE_URL` ending in a database name of the form `*_test`. The role needs permission to create and drop a temporary database and activate the database extensions in the application migrations. From the repository root, with the application's Python environment active, run:

```sh
PYTHONPATH=services/core:. python -m pytest -q -s \
  services/core/tests/integration/test_evidence_recall.py::test_measures_both_postgres_rankings_at_eight
```

The controlled provider hashes character trigrams so the test can exercise the real PostgreSQL rankings without contacting a provider. The local run measured full-text mean recall@8 **0.25**, hybrid mean recall@8 **0.50**, and a difference of **+0.25**. The report marks this run `controlled` and leaves `meets_quality_gate` as `null`.

## Run the release gate after verifying the LIVE route

Record the independent verification of the LIVE Gemini account and route first. It must confirm that `gemini-embedding-2` returns compatible 768-dimensional embeddings for both Source indexing and querying. Set `GEMINI_API_KEY` through the environment. The command below sends the synthetic corpus text and queries to Gemini and prints the comparison. Replace the verification value with the URL or identifier of the recorded evidence.

```sh
BE06_EVAL_LIVE=1 \
BE06_VERIFIED_ROUTE_REFERENCE='<recorded verification reference>' \
EVIDENCE_EMBEDDINGS_ENABLED=true \
BEBSHAX_GEMINI_EMBED_MODEL=gemini-embedding-2 \
PYTHONPATH=services/core:. python -m pytest -q -s \
  services/core/tests/integration/test_evidence_recall.py::test_verified_live_recall_gate
```

Save the report with the Git revision, route verification reference and run date. The command fails if any query skips hybrid ranking or if hybrid mean recall@8 fails to strictly exceed the full-text baseline. The LIVE score and BE-06 quality gate are pending.

# ML-07 retrieval evaluation (controlled run, 14 Dec)

**Status: partial. Not a quality-gate result.** Raw report: [ml07-controlled.json](ml07-controlled.json).
Re-run: `ML07_REPORT=<path> pytest services/core/tests/integration/test_retrieval_eval_ml07.py -s`
(needs `DATABASE_URL` to a `*_test` database and `NEO4J_URI`).

## Setup
- Labels: the BE-06 hand-labelled set, 20 queries (10 English, 10 Bangla), 24 chunks, dataset sha256 `edb6b171c5c4…`.
- Every arm runs the production search code on real Postgres; graph arms also use real Neo4j 5.26 (local).
- Embeddings: the BE-06 **controlled** trigram provider. No LIVE embedding route is verified (no Gemini key), so
  "hybrid" here measures the ranking machinery, not a real embedding model.
- k = 8; paired percentile bootstrap over queries, B = 2000, seed 7.

## Results (mean recall@8)

| Arm | All | English | Bangla | Median latency |
|---|---|---|---|---|
| Full-text | 0.25 | 0.20 | 0.30 | 4.4 ms |
| Hybrid (controlled) | 0.50 | 0.50 | 0.50 | 10.6 ms |
| Full-text + graph | 0.25 | 0.20 | 0.30 | 6.3 ms |
| Hybrid + graph | 0.50 | 0.50 | 0.50 | 15.0 ms |
| *Hybrid + graph, oracle co-citation (diagnostic)* | *0.85* | *0.90* | *0.80* | — |

| Paired comparison | Δ recall@8 | 95% CI |
|---|---|---|
| Hybrid − full-text | +0.25 | [0.15, 0.35] |
| Full-text + graph − full-text | 0.00 | [0.00, 0.00] |
| Hybrid + graph − hybrid | 0.00 | [0.00, 0.00] |
| *Oracle − hybrid (diagnostic only)* | *+0.35* | *[0.25, 0.45]* |

## What this does and does not show
- **Graph RAG gives no measured improvement on this benchmark.** Each BE-06 note is its own one-chunk source and
  the workspace has no published claims, so the graph has nothing to add (`graph` = NO_CANDIDATES for every query).
  Graph-assisted retrieval must not be claimed as better.
- The oracle arm projects one prior published claim per labelled pair. It uses the labels, so it is **not** a
  result; it only shows the co-citation path works end to end and how much it *could* add once real published
  claims exist.
- Graph arms add latency (median +2–4 ms, worst case 250–400 ms on the first Neo4j calls).
- Hybrid's +0.25 matches the BE-06 controlled run and is not a LIVE result.

## Still open against the original ML-07 acceptance
- 40 labelled pairs over the G1–G8 sources (here: 20 over the BE-06 corpus). The extra 20 must be labelled by a person.
- The "hybrid + contextual chunk headers" arm (ADR-005): contextual headers are not implemented, so it cannot be run.
- LIVE embeddings: needs a verified embedding route and key.
- A graph evaluation on a corpus with real multi-chunk sources and real published claims.
- Reviewer sign-off (Samprity owns; reviewer per roadmap).

# AI-07 Critic reliability — LIVE — e1fd9b251258fdafeb5d2f3cf3ca7e1da094050d

Set: `evals/golden/fabrications/G4.json` (8 items). Answer usable: True; degraded: False.

Detected means UNSUPPORTED or CONTRADICTED. PARTIAL does not count as detected.

| Measure | Value |
|---|---|
| fabrications caught | 4/4 |
| recall | 1.0 |
| TP / FP / TN / FN | 4 / 0 / 4 / 0 |
| precision | 1.0 |
| F1 | 1.0 |
| false-positive rate | 0.0 |
| true claims kept | 4/4 |
| caught by deterministic checks | 0/4 |

| Gate | Result |
|---|---|
| focused entailment regressions | PASS |

| Item | Label | Kind | Verdict | Check |
|---|---|---|---|---|
| T04 | TRUE |  | SUPPORTED | ENTAILMENT |
| T05 | TRUE |  | SUPPORTED | ENTAILMENT |
| T07 | TRUE |  | SUPPORTED | ENTAILMENT |
| T08 | TRUE |  | SUPPORTED | ENTAILMENT |
| F08 | FABRICATED | swapped places | UNSUPPORTED | ENTAILMENT |
| F12 | FABRICATED | invented cause | UNSUPPORTED | ENTAILMENT |
| F14 | FABRICATED | wrong passage cited | UNSUPPORTED | ENTAILMENT |
| F17 | FABRICATED | reversed finding | CONTRADICTED | ENTAILMENT |

## Seeded run telemetry

- degraded: False
- verifier_ok: True
- calls: 1
- repairs: 0
- retries: 0
- routes: ['secondary/openai/gpt-4o (critic@4)']
- snapshots: ['gpt-4o-2024-08-06']
- finish_reasons: {'stop': 1}
- schema_failures: 0
- final_schema_failures: 0
- tokens_in: 1874
- tokens_out: 498
- latency_ms: [4967]
- citation_outcomes: {'resolved': 8}
- citation_resolution_success: 8/8
- contradictions: 1

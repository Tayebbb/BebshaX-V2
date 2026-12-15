# AI-07 Critic reliability — LIVE — fd10eed31db94b561f83ce878c692af66697f161

Set: `evals/golden/fabrications/G4.json` (6 items). Answer usable: True; degraded: False.

Detected means UNSUPPORTED or CONTRADICTED. PARTIAL does not count as detected.

| Measure | Value |
|---|---|
| fabrications caught | 3/3 |
| recall | 1.0 |
| TP / FP / TN / FN | 3 / 0 / 3 / 0 |
| precision | 1.0 |
| F1 | 1.0 |
| false-positive rate | 0.0 |
| true claims kept | 3/3 |
| caught by deterministic checks | 0/3 |

| Gate | Result |
|---|---|
| focused entailment regressions | PASS |

| Item | Label | Kind | Verdict | Check |
|---|---|---|---|---|
| T04 | TRUE |  | SUPPORTED | ENTAILMENT |
| T05 | TRUE |  | SUPPORTED | ENTAILMENT |
| T08 | TRUE |  | SUPPORTED | ENTAILMENT |
| F08 | FABRICATED | swapped places | UNSUPPORTED | ENTAILMENT |
| F12 | FABRICATED | invented cause | UNSUPPORTED | ENTAILMENT |
| F14 | FABRICATED | wrong passage cited | UNSUPPORTED | ENTAILMENT |

## Seeded run telemetry

- degraded: False
- verifier_ok: True
- calls: 2
- repairs: 1
- retries: 0
- routes: ['secondary/openai/gpt-4o (critic@3)']
- snapshots: ['gpt-4o-2024-08-06']
- finish_reasons: {'stop': 2}
- schema_failures: 1
- final_schema_failures: 0
- tokens_in: 3338
- tokens_out: 922
- latency_ms: [3359, 2186]
- citation_outcomes: {'resolved': 6}
- citation_resolution_success: 6/6
- contradictions: 1

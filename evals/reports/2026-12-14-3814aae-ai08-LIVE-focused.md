# AI-08 brief writer — LIVE — 3814aae743a893637476a9820558b1692fab0812

2 studies; overall: PASS.

| Study | Status | Sections | Tests | Code fixes | Bangla | Gates |
|---|---|---|---|---|---|---|
| G8-bn | PUBLISHED | SUMMARY, PANEL, ROBUSTNESS | 1 | 1 | 1.0 | PASS |
| G8 | PUBLISHED | SUMMARY, PANEL, ROBUSTNESS | 2 | 0 |  | PASS |

Corrections code applied to the model's drafts:
- G8-bn: added 1 validation test(s) from the catalog

## Run telemetry

| Study | Calls | Input / output tokens | Wall time (s) | Repairs / retries | Synthesizer attempts |
|---|---:|---:|---:|---:|---:|
| G8-bn | 202 | 192479 / 20078 | 68.09 | 52 / 0 | 2 |
| G8 | 211 | 200243 / 19730 | 69.56 | 61 / 0 | 2 |

Repairs and retries are inferred from consecutive adapter attempts for each step. Provider SDK internal retries are outside this count.

Configured routes and prompts: secondary/openai/gpt-4o-2024-08-06 (planner@3), secondary/openai/gpt-4o-2024-08-06 (policy_classifier@3), secondary/openai/gpt-4o-2024-08-06 (synthesizer@3), secondary/openai/gpt-4o-mini (evidence_analyst@6), secondary/openai/gpt-4o-mini (evidence_search@1), secondary/openai/gpt-4o-mini (persona_respondent@2)

Citation resolution and publication used fixtures. UI/export labels and stats parity from the same recorded responses require separate production checks.

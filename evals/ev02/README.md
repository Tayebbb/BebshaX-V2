# EV-02 human review

Copy these CSVs per evaluation. Record the report path (including SHA and mode) and reviewer in each row. Use single-provider, non-degraded LIVE runs. Keep development calibration separate from held-out scoring. Leave missing judgments blank and report incomplete samples. Hide automated verdicts until human labels are locked.

## Plans

Compare each AI-04 plans.json entry with its matching golden study. Give 0 for missing or unusable, 1 for partial and 2 for complete. Record a specific reason for deductions.

| Criterion | 0 | 1 | 2 |
|---|---|---|---|
| Hypotheses | Unrelated | Relevant but vague | Testable and tied to the decision |
| Questions | Miss the decision | Cover only part | Distinguish the proposed options |
| Neutrality | Steer toward one outcome | Some loaded wording | Balanced wording and options |
| Evidence queries | Missing or irrelevant | Broad topic only | Target the hypothesis and market |
| Estimate | Missing | Incomplete | Call and token estimates present |

Sum each row out of 10. Average G1–G8 once each. Require mean ≥7 and zero schema failures in the matching AI-04 report. Report Bangla variants separately.

## Citations

Sample 60 distinct published EVIDENCE claims across all eight studies. Record a stable claim ID and the exact cited span references. Read the spans in context. Mark SUPPORTED when they substantiate the whole claim, PARTIAL when they support only part, or UNSUPPORTED when support is absent or contradicted. Judge an attributed statement against what the source says. Record the conflicting or missing detail.

Require ≥90% SUPPORTED and ≤5% UNSUPPORTED. Compare human and Critic labels on the same claims using Cohen’s κ (≥0.6). Score the 20 seeded fabrications separately for recall (≥90%).

## Persona fidelity

From 100 distinct responses checked by the judge and field rules, randomly draw 30 for human review before revealing flags. Compare each response with its own card. Mark CLEAR or FLAG. For FLAG record the asserted age, occupation, location, household or other attribute and explain whether it conflicts with the card or lacks support. Preferences alone do not establish a demographic attribute.

Report human agreement separately from the full 100-response unsupported attribute rate (≤3%). Include N and 95% bootstrap intervals for sampled metrics per [the evaluation plan](../../planning/08_EVALUATION_AND_DEMO.md).

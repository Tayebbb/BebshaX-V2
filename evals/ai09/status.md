# AI-09 and AI-11 status

- AI-09 robustness sweep: **automated acceptance PASS**, FAKE and LIVE on the demo study (G4 and G4-bn)
- AI-11 bounded replan: **automated acceptance PASS**, FAKE termination control and LIVE
- Production integration: **OPEN**, pending ML-05 robustness scoring, ML-04 statistics and ML-02 selection
- Roadmap review: **PENDING**, Pantha for AI-09 and Sazid for AI-11
- Formal acceptance: **OPEN**

## Evidence

The [LIVE report](../reports/2026-12-14-02d7c57-ai09-LIVE.md) ran G4 and G4-bn on `gpt-4o-2024-08-06` for both tiers. Both published with robustness verdicts: G4 had 1 stable, 3 fragile and 1 inconclusive finding, and G4-bn had 2 fragile and 2 inconclusive. In both runs the Critic reported a coverage gap. Each run started exactly one extra research round, emitted `replan.started`, ran a second Critic pass, and then stopped.

The ALT_MODEL variant was dropped in LIVE, with the stated reason, because both tiers used the same model. The cross-model comparison belongs to AX-AI-04.

The [FAKE report](../reports/2026-12-14-02d7c57-ai09-FAKE.md) adds two controls. With the sweep disabled in the plan, the run emits `robustness.skipped` with reason `DISABLED_IN_PLAN`. With a verifier that reports the same gap on every pass, the run makes exactly one replan and then stops.

Unit tests in `test_sweep.py` and `test_replan.py` cover the budget cases. A sweep variant that does not fit the budget is dropped with "not enough budget", and a replan round that does not fit is not started. They also cover resume after a crash and the case with no second model.

## Limits

Panel selection, statistics, robustness scoring and citations used the `FakeTools` stand-ins. This measures the workflow: variants, events, budget handling and termination. It does not measure the quality of ML-05's stable/fragile scoring. Rerun this check after ML-05 and ML-04 replace the stand-ins.

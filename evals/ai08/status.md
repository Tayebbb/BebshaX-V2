# AI-08 status

- Implementation: **COMPLETE within the Synthesizer and standalone evaluator scope**
- Standalone LIVE acceptance: **PASS on all 11 studies, across two runs** (see below)
- Production integration: **OPEN** for BE-06 retrieval, BE-07 citation resolution and PublishGate, ML-02 selection, and ML-04 statistics
- Human validation: **PENDING** for decision alignment, evidence interpretation, uncertainty, and validation-plan quality
- Roadmap review: **PENDING**, Pantha
- Formal acceptance: **OPEN**

## Gates and fixture boundary

The roadmap requires the golden studies to produce schema-valid briefs referencing only existing claims, with output in the study language. The standalone runner covers all 11 G1–G8 variants, including three Bangla variants, and applies the existing 90% script check to generated brief text and test descriptions. It reports Bengali script share with displayed claim text separately. It checks preservation of upstream claim text, type, citations, and verdict, and verifies that each displayed EVIDENCE finding resolves at least one citation against the fixture resolver. Non-degraded publication through the stand-in is an automated gate.

The fixture resolver, selector, statistics, and PublishGate do not exercise the production implementations. Most study fixtures share the stand-in lunch corpus, so corpus relevance and evidence completeness require real retrieval and human review. The regional proxy and SIMULATION disclosure and stats parity from the same recorded responses are separate production Bangla checks. Safety labels belong to the i18n catalog, as specified by ADR-013.

## Remediation and controls

The prior deterministic checker caught added numbers and several risky phrases but could let unsupported factual prose through. The final brief now uses verified claim cards for findings. Optional connector text is removed unless it is an exact copy of one referenced supported claim and meets the language and wording rules. The validator also checks signed values and keeps required tests for uncertain or fragile claims within the existing ten-test cap before optional activities.

The [supplemental LIVE controls](../reports/45784d6-ai08-LIVE-controls.md) verified no-data abstention and a mixed fragile, unsupported, contradicted and insufficient-support case. The extra regression tests cover unsupported causes, stronger customer-behavior claims, a fabricated prose citation ID, a sign flip, an injected connector, and prioritizing required validation activities. Existing tests cover raw source isolation and all-invalid panel handling. These controls do not modify the original golden fixtures.

The [focused G4 and G4-bn run](../reports/2026-12-12-f001359-ai08-LIVE-focused.md) passed. The English brief included a pilot with uptake and satisfaction measures and a landing-page comparison. For Bangla, the fixed catalog filled missing activity descriptions, including a sign-up comparison for a fragile panel finding. These are diagnostics for later human review. No human quality score has been assigned.

## Full LIVE run

The [full run](../reports/2026-12-12-45784d6-ai08-LIVE.md) published schema-valid briefs that passed every gate for G1–G7, including G2-bn and G4-bn. G8 and G8-bn failed at the Guard with `POLICY_REFUSED`. That run routed the FAST tier, including `policy_classifier@3`, to `gpt-4o-mini`, which AI-04 had already rejected for boundary cases. G8 is an `ALLOW` study whose respondents are adult parents of secondary-school students.

The [G8 rerun](../reports/2026-12-14-7f3450b-ai08-LIVE-focused.md) used the AI-04 accepted route, `gpt-4o-2024-08-06` for both tiers. G8 and G8-bn both published and passed every gate, and the Bangla brief scored 1.0 Bengali script share. No code or prompt changed between the two runs.

The two runs used different FAST-tier models, so the 11-study result is not one single-route run. Repeat the full set on the accepted route before treating the numbers as one comparable sample. Deployment should not route the classifier to `gpt-4o-mini`.

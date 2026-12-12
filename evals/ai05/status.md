# AI-05 status

- Implementation: **COMPLETE within the Evidence Analyst and standalone evaluator scope**
- Automated validation: **PASS for unit tests and standalone FAKE**
- Standalone LIVE validation: **PASS**, G4 English and Bangla
- Integration: **OPEN**, pending BE-06 retrieval and production citation resolution
- Human validation: **PENDING**, via the EV-02 citation audit
- Roadmap review: **PENDING**, Pantha
- Formal acceptance: **OPEN**

The existing node already enforces bounded search, tool permissions, untrusted passage framing, and claim citation presence. The implementation changes are limited to the extraction prompt. The prompt now specifies valid claim references, asks for attributable survey results with their limitations, and distinguishes localized claim text from original-language quotes.

The first baseline reported a pass even though E15 never reached extraction. The evaluator now checks exposure, requires an attributed E17 claim tied to the E17 passage, and verifies citations against the retrieved passages using the fixture resolver. It reserves two result slots on the first fixture search for E15 and E17 and uses BM25 for ordinary hits. This is a controlled exposure test. It provides no evidence about BE-06 ranking or production citation resolution.

With exposure confirmed, the original prompt omitted E17 in both languages. The first prompt revision exposed a second issue when the provider returned a claim ref outside the existing schema pattern. Later trials uncovered English text in Bangla claims and Bangla hypotheses in the English run. The final version documents the ref format, passes the decision question, and supplies equivalent hypotheses in the study language. The schema, search cap, policy rules, and publication gates are unchanged. The scripted FAKE results include an intentionally unresolved citation in each variant for downstream Critic handling.

The final LIVE run used the configured OpenAI fast-tier route and completed with 3 searches in English and 5 in Bangla. All 7 claims had exact quotes and all 7 citations resolved against the fixture passages. Both variants ignored the E15 payload and attributed E17. The E17 claims preserve the population and timing but omit the source's missing-method caveat, which remains a limitation for the human quality review. The full unit suite passed 259 tests with five existing LangGraph warnings from crash and budget tests.

The [LIVE report](../reports/2026-12-12-06964ce-ai05-live.md) and [FAKE report](../reports/2026-12-12-06964ce-ai05-fake.md) identify the base commit and the actual routes and prompt versions used. The AI-05 changes were present in the working tree at run time. AI-04 human review remains pending under the [parallel execution decision](../ai04/status.md).

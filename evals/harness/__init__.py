"""EV-01 eval harness (owner: Sazid). Runs golden studies through the agent core's public entry
points (ResearchRunner + ports) in FAKE/LIVE/LOCAL, measures, and writes evals/reports/<date>-<sha>-*.md.

Shared by the EV-04 edge suite, EV-05 load test and EV-06 chaos tests (e2e/). Degraded runs are
excluded from every metric (08 §1) and listed separately.
"""

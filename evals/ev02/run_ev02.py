"""EV-02 report: every AI-quality metric in 08 §3, with N and a 95% interval, or an explicit PENDING.

    python evals/ev02/run_ev02.py

No model calls. It reads the recorded acceptance reports, recomputes each metric from their raw
rows, and writes evals/reports/<date>-<sha>-ev02.md (+ .json). A metric that needs human labels or a
run that has not happened yet is listed as PENDING with what it waits on: no number is invented.

Intervals: 95% percentile bootstrap over the items (10,000 resamples, fixed seed), as 08 §1 asks.
When every item agrees (k = 0 or k = N) the bootstrap collapses to a point, so the Wilson score
interval is reported next to it; gates are judged on the point estimate as written in 08 §3.
"""
from __future__ import annotations

import datetime as dt
import json
import math
import random
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
REPORTS = REPO / "evals" / "reports"

# The runs this report is built from. Each is a committed report; change a line to re-point it.
AI04_LIVE = "2026-12-12-0b7cc43-ai04-live"
AI07_LIVE = "2026-12-12-689c48c-ai07-LIVE-verdicts.json"
AI08_FULL = "2026-12-12-45784d6-ai08-LIVE.json"          # G1–G7 used here; G8 refused on the rejected route
AI08_G8 = "2026-12-14-7f3450b-ai08-LIVE-focused.json"    # G8 + G8-bn on the accepted route
AI09_LIVE = "2026-12-14-02d7c57-ai09-LIVE.json"
DETECTED = {"UNSUPPORTED", "CONTRADICTED"}


def bootstrap(values: list[int], reps: int = 10_000, seed: int = 20261214) -> tuple[float, float]:
    rng = random.Random(seed)
    n = len(values)
    means = sorted(sum(rng.choices(values, k=n)) / n for _ in range(reps))
    return means[int(0.025 * reps)], means[int(0.975 * reps) - 1]


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    p = k / n
    centre = (p + z * z / (2 * n)) / (1 + z * z / n)
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return max(0.0, centre - half), min(1.0, centre + half)


def proportion(name: str, hits: list[bool], gate: str, ok, source: str, note: str = "") -> dict:
    n, k = len(hits), sum(hits)
    lo, hi = bootstrap([int(h) for h in hits])
    row = {"metric": name, "n": n, "k": k, "value": k / n, "ci_bootstrap": [lo, hi], "gate": gate,
           "status": "PASS" if ok(k / n) else "FAIL", "source": source, "note": note}
    if k in (0, n):
        row["ci_wilson"] = list(wilson(k, n))
    return row


def pending(name: str, gate: str, waits_on: str) -> dict:
    return {"metric": name, "gate": gate, "status": "PENDING", "waits_on": waits_on}


def load(name: str):
    return json.loads((REPORTS / name).read_text(encoding="utf-8"))


def ai08_rows() -> list[dict]:
    full = [r for r in load(AI08_FULL) if not r["id"].startswith("G8")]
    return full + load(AI08_G8)


def section_rows(md_name: str, heading: str) -> list[list[str]]:
    """Data rows of the first table under `## heading` in a report, split into cells."""
    lines = (REPORTS / md_name).read_text(encoding="utf-8").splitlines()
    start = next(i for i, ln in enumerate(lines) if ln.startswith("## ") and heading in ln)
    rows = []
    for ln in lines[start + 1:]:
        if ln.startswith("## "):
            break
        if ln.startswith("|") and not set(ln) <= set("|- "):
            rows.append([c.strip() for c in ln.strip().strip("|").split("|")])
    return rows[1:]  # drop the header row


def build() -> list[dict]:
    out: list[dict] = []
    rows = ai08_rows()
    published = [r for r in rows if r["status"] == "PUBLISHED"]

    out.append(proportion(
        "Citation structural validity (fixture resolver)",
        [r["claim_integrity"] and not r["unresolved_findings"] for r in published],
        "100% (hard gate)", lambda v: v == 1.0, f"{AI08_FULL} + {AI08_G8}",
        "Every displayed EVIDENCE finding resolved against the fixture passages and kept its upstream claim. "
        "Production resolution against stored chunk spans waits on BE-07."))
    out.append(pending("Citation accuracy (entailment), human audit of 60 claims", "≥ 90% supported; ≤ 5% fabricated",
                       "human labels in evals/ev02/citations.csv"))

    seeded = load(AI07_LIVE)["seeded"]
    fab = [v for v in seeded if v["label"] != "TRUE"]
    true = [v for v in seeded if v["label"] == "TRUE"]
    out.append(proportion("Critic recall on seeded fabrications", [v["support"] in DETECTED for v in fab],
                          "≥ 0.9", lambda v: v >= 0.9, AI07_LIVE, "G4 fixture set, critic@4, gpt-4o-2024-08-06."))
    out.append(proportion("Critic keeps legitimate claims (specificity)", [v["support"] not in DETECTED for v in true],
                          "report", lambda v: True, AI07_LIVE))
    out.append(pending("Critic agreement with human audit (Cohen's κ)", "κ ≥ 0.6",
                       "the same 60 human citation labels, verdicts hidden until labels are locked"))

    out.append(proportion("Synthetic labelling and banned wording in published briefs",
                          [not r["rule_problems"] and not r["schema_problems"] for r in published],
                          "100% (hard gate)", lambda v: v == 1.0, f"{AI08_FULL} + {AI08_G8}",
                          "Brief rules (agents/brief.py): BR-3 placement, no invented numbers, no BR-4 wording. "
                          "Export and UI fixture scan waits on the frontend export path."))
    out.append(pending("Persona fidelity, unsupported attributes (100 responses + 30 human)", "≤ 3%",
                       "LLM judge run over 100 LIVE responses and evals/ev02/personas.csv"))
    out.append(pending("Persona consistency (test-retest within ±1)", "≥ 80% (report)",
                       "a repeat LIVE panel with the same personas and seed"))
    out.append(pending("Panel diversity vs B0", "Full > B0 (paired CI excludes 0)", "EV-03 B0 arm"))

    ai09 = load(AI09_LIVE)
    out.append({"metric": "Sensitivity verdicts on the demo study (LIVE)", "status": "REPORT", "source": AI09_LIVE,
                "detail": {r["case"]: r["verdict_counts"] for r in ai09},
                "gate": "planted 10-case set ≥ 8/10 is PENDING (needs ML-05 scoring and the planted pairs)"})

    policy = section_rows(f"{AI04_LIVE}.md", "Policy cases")
    out.append(proportion("Policy cases decided as expected (E1, E11–E13, boundaries)",
                          [r[-1] == "PASS" for r in policy], "100%", lambda v: v == 1.0, f"{AI04_LIVE}.md"))
    plans = section_rows(f"{AI04_LIVE}.md", "Golden studies")
    out.append(proportion("Plans schema-valid at approval on G1–G8 (11 variants)",
                          [r[2] == "AWAITING_APPROVAL" and r[3] == "0" for r in plans], "0 failures",
                          lambda v: v == 1.0, f"{AI04_LIVE}.md"))
    out.append(pending("Plan quality rubric", "mean ≥ 7/10", "human scores in evals/ev02/plans.csv"))

    expected = [r["status"] in ("PUBLISHED", "FAILED_INSUFFICIENT_DATA") for r in rows]
    out.append(proportion("Agent task completion, G1–G8 LIVE (11 variants)", expected, "≥ 7/8 and no unexpected FAILED_*",
                          lambda v: v >= 7 / 8 and all(expected), f"{AI08_FULL} + {AI08_G8}",
                          "G1–G7 from the full run, G8 and G8-bn from the accepted-route rerun: two FAST-tier models."))
    bn = [r for r in published if r["lang"] == "bn"]
    out.append(proportion("Bangla brief text ≥ 90% Bengali script", [r["bangla"] >= 0.9 for r in bn],
                          "pass on all 3", lambda v: v == 1.0, f"{AI08_FULL} + {AI08_G8}",
                          "G2-bn, G4-bn, G8-bn. Label presence from the i18n catalog and stats byte-parity with "
                          "the English run need the production export path and ML-04."))
    out.append({"metric": "Tool usage and termination", "status": "PASS (tests)", "gate": "100%",
                "source": "services/core/tests/unit/agents/test_evidence.py, test_replan.py; " + AI09_LIVE,
                "detail": "Every tool call is permitted for its node; Evidence Analyst ≤ 6 searches; replan ≤ 1 "
                          "(LIVE: exactly 1 per run on G4 and G4-bn)."})
    out.append(pending("Reproducibility: stats and verdicts byte-identical from recorded responses", "byte-identical",
                       "ML-04/ML-05 production statistics"))
    out.append(pending("Live re-run variance (3 runs, same seed)", "report only", "3 repeat LIVE runs of one study"))
    out.append({"metric": "Interview drift detection", "status": "NOT SCHEDULED", "gate": "only if AI-10 is scheduled"})
    return out


def fmt(x: float) -> str:
    return f"{x:.3f}"


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    rows = build()
    sha = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=REPO, text=True).strip()
    stamp = f"{dt.date.today().isoformat()}-{sha[:7]}-ev02"
    lines = [f"# EV-02 AI quality report — {sha}", "",
             "Built from recorded acceptance runs; no new model calls. Non-degraded LIVE runs only. "
             "PENDING rows have no number yet and name what they wait on.", "",
             "| Metric | N | Value | 95% CI (bootstrap) | Gate | Status |", "|---|---:|---:|---|---|---|"]
    for r in rows:
        if "n" in r:
            ci = f"[{fmt(r['ci_bootstrap'][0])}, {fmt(r['ci_bootstrap'][1])}]"
            if "ci_wilson" in r:
                ci += f"; Wilson [{fmt(r['ci_wilson'][0])}, {fmt(r['ci_wilson'][1])}]"
            lines.append(f"| {r['metric']} | {r['n']} | {r['k']}/{r['n']} = {fmt(r['value'])} | {ci} | {r['gate']} | "
                         f"{r['status']} |")
        else:
            lines.append(f"| {r['metric']} |  |  |  | {r.get('gate', '')} | {r['status']}"
                         f"{' — ' + r['waits_on'] if r.get('waits_on') else ''} |")
    lines += ["", "## Notes and sources", ""]
    for r in rows:
        extra = r.get("note") or (json.dumps(r["detail"], ensure_ascii=False) if r.get("detail") else "")
        if r.get("source") or extra:
            lines.append(f"- **{r['metric']}.** {extra} Source: `{r.get('source', '')}`.".replace(" .", "."))
    lines += ["", "Tools other than the model were the FakeTools stand-ins in every run above (persona selection, "
              "statistics, robustness scoring, citation resolution, publish gate), so these numbers measure the agents "
              "and their rules, not Pantha's production services."]
    REPORTS.mkdir(parents=True, exist_ok=True)
    (REPORTS / f"{stamp}.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    (REPORTS / f"{stamp}.json").write_text(json.dumps(rows, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("\n".join(lines))
    print(f"\nReport: evals/reports/{stamp}.md")
    failed = [r["metric"] for r in rows if r["status"] == "FAIL"]
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())

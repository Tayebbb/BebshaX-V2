"""Check the evidence ledger: every backticked path exists and every backticked commit is in git.

Run from anywhere: python docs/submission/check_ledger.py   (exit 1 on any problem)
"""
from __future__ import annotations

import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
LEDGER = ROOT / "docs" / "submission" / "evidence-ledger.md"
TICK = re.compile(r"`([^`]+)`")
SHA = re.compile(r"[0-9a-f]{7,40}")
# Phrases that must not appear as claims in public-facing pages (ledger "Never claim" list).
PUBLIC = [ROOT / "docs" / "method-and-results.md", ROOT / "docs" / "submission" / "demo-labels.md"]
FORBIDDEN = re.compile(r"more diverse panel|improves? retrieval|production[- ]ready|proven demand|real customers say"
                       r"|validated demand|represents? the (real )?population", re.I)
NEGATION = re.compile(r"\b(no|not|never|don't|do not)\b", re.I)
PATHISH = re.compile(r"^[\w./-]+\.(py|md|json|yaml|yml|csv|txt)$")


def commit_exists(sha: str) -> bool:
    return subprocess.run(["git", "cat-file", "-e", f"{sha}^{{commit}}"], cwd=ROOT,
                          capture_output=True).returncode == 0


def main() -> int:
    problems, paths, shas = [], 0, 0
    for n, line in enumerate(LEDGER.read_text(encoding="utf-8").splitlines(), 1):
        if not line.startswith("|"):
            continue
        toks = TICK.findall(line)
        row_shas = [t for t in toks if SHA.fullmatch(t)]
        row_paths = [t for t in toks if PATHISH.match(t) and "/" in t]
        if row_shas and row_paths and (ROOT / row_paths[0]).exists():
            last = subprocess.run(["git", "log", "-1", "--format=%h", "--", row_paths[0]], cwd=ROOT,
                                  capture_output=True, text=True).stdout.strip()
            if last and not last.startswith(row_shas[0][:7]) and not row_shas[0].startswith(last):
                problems.append(f"line {n}: {row_paths[0]} last changed in {last}, ledger says {row_shas[0]}")
        for tok in toks:
            if SHA.fullmatch(tok):
                shas += 1
                if not commit_exists(tok):
                    problems.append(f"line {n}: commit {tok} not found")
            elif PATHISH.match(tok) and "/" in tok:
                paths += 1
                if not (ROOT / tok).exists():
                    problems.append(f"line {n}: missing path {tok}")
    for page in PUBLIC:
        for n, line in enumerate(page.read_text(encoding="utf-8").splitlines(), 1):
            if FORBIDDEN.search(line) and not NEGATION.search(line):
                problems.append(f"{page.name} line {n}: unsupported claim wording: {FORBIDDEN.search(line).group(0)}")
    for p in problems:
        print(p)
    print(f"checked {paths} paths and {shas} commits: {len(problems)} problem(s)")
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Bangla vocabulary sweep for SIMPLICITY RULE 9.

The English values were rewritten in earlier passes; this pass finishes the
Bangla table. The rule's mapping is applied in Bangla:

    Study  -> সিদ্ধান্ত (decision)
    Run    -> বিশ্লেষণ (analysis)
    Plan   -> গবেষণা পরিকল্পনা (research plan)
    Scenario -> বিকল্প (option)
    Evidence -> উৎস (sources)
    Persona -> সিমুলেটেড ক্রেতা (simulated customer)
    Brief  -> সিদ্ধান্তের সারসংক্ষেপ (decision brief)

Only i18n *values* in the Bangla table change. Keys keep their old names so
call sites do not move. The Bangla table is detected as the block that follows
the `bn` marker, so the English table is never touched.

Run from the repo root:  python apps/web/scripts/rewrite-vocabulary-bn.py
"""

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
WEB = ROOT / "apps" / "web" / "src"

# Longer phrases first: each entry is (old, new).
REPLACEMENTS = [
    # Decision brief / brief.
    ("সিদ্ধান্তের সংক্ষিপ্তসার", "সিদ্ধান্তের সারসংক্ষেপ"),
    ("গবেষণা সংক্ষিপ্তসার", "সিদ্ধান্তের সারসংক্ষেপ"),
    ("সংক্ষিপ্তসারের অংশ", "সারসংক্ষেপের অংশ"),
    ("সংক্ষিপ্তসার", "সারসংক্ষেপ"),
    # Sources / evidence.
    ("প্রমাণের খতিয়ান", "উৎসের খতিয়ান"),
    ("প্রমাণ সংগ্রহ", "উৎস সংগ্রহ"),
    ("অতিরিক্ত প্রমাণ", "অতিরিক্ত উৎস"),
    ("প্রমাণ", "উৎস"),
    # Simulated customer / persona.
    ("কৃত্রিম পারসোনা", "সিমুলেটেড ক্রেতা"),
    ("পারসোনা", "সিমুলেটেড ক্রেতা"),
    # Analysis / run.
    ("রান", "বিশ্লেষণ"),
    # Option / scenario.
    ("বিকল্পসমূহ", "বিকল্প"),
    ("সিদ্ধান্তসমূহ", "সিদ্ধান্ত"),
    # Study / research used as the noun for a study.
    ("গবেষণা", "বিশ্লেষণ"),
]

KEY_RE = re.compile(r"^\s*'([^']+)'\s*:")
# A Bangla table starts at a line that opens the "bn" table and ends at the
# closing brace of that object. Both shapes exist in the tree:
#   const bn: Record<...> = {     (message files)
#   bn: {                          (the i18n.ts messages table)
BN_START_RE = re.compile(r"^\s*(const\s+bn\b|bn\s*:)\s*.*\{\s*$")
BN_END_RE = re.compile(r"^\s*\}")


def bangla_span(lines: list[str]) -> tuple[int, int] | None:
    start = None
    for index, line in enumerate(lines):
        if BN_START_RE.match(line):
            start = index
            break
    if start is None:
        return None
    for index in range(start + 1, len(lines)):
        if BN_END_RE.match(lines[index]):
            return start, index
    return None


def rewrite(path: Path) -> int:
    lines = path.read_text(encoding="utf-8").split("\n")
    span = bangla_span(lines)
    if span is None:
        return 0
    start, end = span
    changed = 0
    for index in range(start + 1, end):
        line = lines[index]
        if not KEY_RE.match(line):
            continue
        head, sep, tail = line.partition(":")
        new_tail = tail
        for old, new in REPLACEMENTS:
            if old != new and old in new_tail:
                new_tail = new_tail.replace(old, new)
        if new_tail != tail:
            changed += 1
            lines[index] = head + sep + new_tail
    if changed:
        path.write_text("\n".join(lines), encoding="utf-8", newline="\n")
    return changed


def main() -> int:
    total = 0
    for name in ("i18n.ts", "study-messages.ts", "run-messages.ts", "integration-messages.ts", "journey-messages.ts", "landing-messages.ts"):
        path = WEB / name
        if not path.exists():
            continue
        count = rewrite(path)
        if count:
            print(f"{name}: {count} values rewritten")
            total += count
    print(f"total rewritten: {total}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

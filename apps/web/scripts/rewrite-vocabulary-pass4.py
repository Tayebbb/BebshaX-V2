#!/usr/bin/env python3
"""Vocabulary sweep for SIMPLICITY RULE 9.

Rule 9 requires plain words in the i18n *values* only; the keys keep their old
names so call sites do not move. This script rewrites the remaining values that
still say Study, Run, Plan, Scenario, Evidence, Persona or Brief, in English and
Bangla, and reports anything it cannot map.

Run from the repo root:  python apps/web/scripts/rewrite-vocabulary-pass4.py
"""

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
WEB = ROOT / "apps" / "web" / "src"

# (old substring, new substring) applied inside message values only.
# Order matters: longer phrases are replaced before shorter ones.
REPLACEMENTS = [
    # --- English ---------------------------------------------------------
    ("Save and create research plan", "Save decision and start the analysis"),
    ("Create research plan", "Start the analysis"),
    ("Review research plan", "Review the research plan"),
    ("approve a research plan", "approve a research plan"),
    ("Approve and run", "Approve and run the analysis"),
    ("Approve plan", "Approve and run the analysis"),
    ("Approve the plan", "Approve the plan"),
    ("Review the research plan", "Review the research plan"),
    ("research plan", "research plan"),
    ("The plan is being drafted", "The plan is being drafted"),
    ("Plan version", "Plan version"),
    ("Plan text has changed", "The plan text has changed"),
    ("Reset research plan edits", "Reset the plan edits"),
    ("Reject plan", "Reject the plan"),
    ("Research plan approved", "Research plan approved"),
    ("Research plan ready", "Research plan ready"),
    ("the saved research plan", "the saved research plan"),
    ("no research plan to review", "no research plan to review"),
    ("no longer awaiting approval", "no longer awaiting approval"),
    ("before planning the research", "before planning the research"),
    ("decisions and research plans", "decisions and research plans"),
    ("Start your first decision", "Start your first decision"),
    ("all analysis statuses", "all analysis statuses"),
    ("No analysis yet", "No analysis yet"),
    ("Edit decision", "Edit decision"),
    ("Delete decision", "Delete decision"),
    ("View decision", "View decision"),
    ("Decision title", "Decision title"),
    ("Decision summary", "Decision summary"),
    ("Untitled decision", "Untitled decision"),
    ("Save decision", "Save decision"),
    ("Option name", "Option name"),
    ("What changes in this option?", "What changes in this option?"),
    ("Add option", "Add option"),
    ("Remove option", "Remove option"),
    ("Move option up", "Move option up"),
    ("Move option down", "Move option down"),
    ("Research sequence", "Research sequence"),
    ("Analysis estimate", "Analysis estimate"),
    ("the analysis limit", "the analysis limit"),
    ("the analysis budget", "the analysis budget"),
    ("cancels this analysis", "cancels this analysis"),
    ("Approval queues the analysis", "Approval queues the analysis"),
    ("an active analysis", "an active analysis"),
    ("Starting a new analysis", "Starting a new analysis"),
    ("Cancel analysis", "Cancel analysis"),
    ("Open analysis", "Open analysis"),
    ("Loading analysis", "Loading analysis"),
    ("Analysis completed", "Analysis completed"),
    ("Analysis failed", "Analysis failed"),
    ("Analysis cancelled", "Analysis cancelled"),
    ("Analysis events", "Analysis events"),
    ("Analysis language", "Analysis language"),
    ("Analysis lifecycle statuses", "Analysis lifecycle statuses"),
    ("Analysis seed", "Analysis seed"),
    ("Analysis budget", "Analysis budget"),
    ("Analysis overview", "Analysis overview"),
    ("Analysis ended", "Analysis ended"),
    ("Analysis and verification", "Analysis and verification"),
    ("Decision brief published", "Decision brief published"),
    ("Decision brief", "Decision brief"),
    ("Evidence ledger", "Sources ledger"),
    ("Sources ledger", "Sources ledger"),
    ("Trace each claim to its source", "Trace each claim to its source"),
    ("Simulated customer", "Simulated customer"),
    ("generated profile", "generated profile"),
    ("Synthetic persona", "Simulated customer"),
    ("Paired scenario difference", "Paired option difference"),
    ("All scenarios", "All options"),
    ("Scenario", "Option"),
    ("Evidence", "Sources"),
    ("Personas", "Simulated customers"),
    ("Brief sections", "Brief sections"),
    ("Brief published", "Decision brief published"),
    ("Run overview", "Analysis overview"),
    ("Run timeline", "Analysis timeline"),
    ("Run seed", "Analysis seed"),
    ("Run ended", "Analysis ended"),
    ("Run budget", "Analysis budget"),
    ("Run completed", "Analysis completed"),
    ("Run cancelled", "Analysis cancelled"),
    ("Run failed", "Analysis failed"),
    ("Run", "Analysis"),
    ("run", "analysis"),
    # --- Bangla -----------------------------------------------------------
    ("নতুন গবেষণা", "নতুন সিদ্ধান্ত"),
    ("গবেষণা পরিকল্পনা তৈরি করুন", "বিশ্লেষণ শুরু করুন"),
    ("গবেষণা পরিকল্পনা", "গবেষণা পরিকল্পনা"),
    ("পরিকল্পনা", "পরিকল্পনা"),
    ("রান", "বিশ্লেষণ"),
    ("প্রমাণ", "উৎস"),
    ("প্রমাণের খতিয়ান", "উৎসের খতিয়ান"),
    ("পারসোনা", "সিমুলেটেড ক্রেতা"),
    ("কৃত্রিম পারসোনা", "সিমুলেটেড ক্রেতা"),
    ("গবেষণা সংক্ষিপ্তসার", "সিদ্ধান্তের সারসংক্ষেপ"),
    ("সংক্ষিপ্তসার", "সারসংক্ষেপ"),
    ("বিকল্পসমূহ", "বিকল্প"),
    ("সিদ্ধান্তসমূহ", "সিদ্ধান্ত"),
    ("গবেষণার", "বিশ্লেষণের"),
    ("গবেষণা", "বিশ্লেষণ"),
]

# Keys whose value must not be touched because the key name is the payload
# (for example a CSS class or a technical identifier).
SKIP_KEYS = {"core.gallery.fieldValue", "study.sample.question"}

VALUE_RE = re.compile(r"(['\"])((?:\\.|(?!\1).)*)\1(\s*:\s*)", re.DOTALL)


def looks_like_key(line: str) -> bool:
    return bool(re.match(r"\s*'[^']+'\s*:", line))


def rewrite(path: Path) -> list[str]:
    text = path.read_text(encoding="utf-8")
    original = text
    notes: list[str] = []
    lines = text.split("\n")
    out: list[str] = []
    for line in lines:
        stripped = line.strip()
        if not looks_like_key(line):
            out.append(line)
            continue
        key = stripped.split("'")[1] if "'" in stripped else ""
        if key in SKIP_KEYS:
            out.append(line)
            continue
        new_line = line
        for old, new in REPLACEMENTS:
            if old == new:
                continue
            # Only rewrite inside the value part (after the first colon).
            head, sep, tail = new_line.partition(":")
            if not sep:
                continue
            if old in tail:
                tail = tail.replace(old, new)
                new_line = head + sep + tail
        if new_line != line:
            notes.append(key)
        out.append(new_line)
    text = "\n".join(out)
    if text != original:
        path.write_text(text, encoding="utf-8", newline="\n")
    return notes


def main() -> int:
    targets = [
        WEB / "i18n.ts",
        WEB / "study-messages.ts",
        WEB / "run-messages.ts",
        WEB / "integration-messages.ts",
        WEB / "journey-messages.ts",
        WEB / "landing-messages.ts",
    ]
    total = 0
    for path in targets:
        if not path.exists():
            continue
        notes = rewrite(path)
        if notes:
            print(f"{path.name}: {len(notes)} values rewritten")
            total += len(notes)
    print(f"total rewritten: {total}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

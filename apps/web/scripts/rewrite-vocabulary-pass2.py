"""Second vocabulary pass: the strings the first pass did not reach.

The first pass replaced whole phrases; this one replaces the remaining bare
occurrences of Study, Run, Plan, Scenario, Evidence, Persona and Brief in
visible values. Phrases that are already correct stay as they are: "decision
brief", "supporting evidence", "a research plan" and "the run of a program"
are the plain-language words the spec asks for.

    python apps/web/scripts/rewrite-vocabulary-pass2.py
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
SRC = ROOT / "apps" / "web" / "src"

# key -> (old, new). Matched once per value, longest old first.
REPLACEMENTS: dict[str, list[tuple[str, str]]] = {
    # --- i18n.ts -------------------------------------------------------
    "brand.tagline": [("with evidence", "with cited sources")],
    "about.titleEmphasis": [("BebshaX brief", "BebshaX decision brief")],
    # --- study-messages.ts --------------------------------------------
    "study.deleteHelp": [
        ("deletes the study, its sources, and associated Runs",
         "deletes the decision, its sources, and associated analyses"),
    ],
    "study.readHelp": [
        ("inspect studies and plans", "inspect decisions and research plans"),
    ],
    "study.scenarios": [("Scenarios", "Options")],
    "study.unsavedHelp": [("edits to the study", "edits to the decision")],
    "study.activeHelp": [
        ("This study already has a Run in progress",
         "This decision already has an analysis in progress"),
        ("changes to the study", "changes to the decision"),
        ("review the current Run", "review the current analysis"),
    ],
    "study.sourceHelp": [("to this study", "to this decision")],
    "study.sourceSave": [("Save the study", "Save the decision")],
    "study.sourceRemoveHelp": [("from the study", "from the decision")],
    "study.planHelp": [("before authorizing the Run", "before authorizing the analysis")],
    "study.planUnavailable": [("This Run has no", "This analysis has no")],
    "study.planQueries": [("Evidence queries", "Source queries")],
    "study.planMinimum": [("Minimum personas", "Minimum simulated customers")],
    "study.planRejectHelp": [
        ("cancels this Run", "cancels this analysis"),
        ("another plan from the study", "another research plan from the decision"),
    ],
    "study.planInvalid": [("distinct evidence queries", "distinct source queries")],
    # --- integration-messages.ts ---------------------------------------
    "run.languages": [("Run language", "Analysis language")],
    "event.evidence.claims_extracted": [("Evidence claims extracted", "Source claims extracted")],
    "core.citation.syntheticDisclosure": [
        ("a synthetic persona", "a simulated customer"),
    ],
    "core.claim.syntheticDisclosure": [
        ("a generated persona claim", "a generated customer claim"),
    ],
    "core.gallery.noIntervals": [("This Run has no", "This analysis has no")],
    "core.gallery.runStatuses": [("Run lifecycle statuses", "Analysis lifecycle statuses")],
    "core.gallery.filterEvidence": [("Evidence", "Sources")],
    # --- journey-messages.ts -------------------------------------------
    "journey.brief": [("Read the brief", "Read the decision brief")],
    "nextStep.approveHelp": [("before the Run starts", "before the analysis starts")],
    "nextStep.completeHelp": [("The brief is published", "The decision brief is published")],
}

BANGLA_REPLACEMENTS: dict[str, list[tuple[str, str]]] = {
    "study.scenarios": [("বিকল্পসমূহ", "বিকল্প")],
    "study.deleteHelp": [("গবেষণা, এর উৎস ও সংশ্লিষ্ট রান", "সিদ্ধান্ত, এর উৎস ও সংশ্লিষ্ট বিশ্লেষণ")],
    "study.readHelp": [("গবেষণা ও পরিকল্পনা", "সিদ্ধান্ত ও গবেষণা পরিকল্পনা")],
    "study.planHelp": [("রান অনুমোদনের আগে", "বিশ্লেষণ অনুমোদনের আগে")],
    "study.planUnavailable": [("এই রানের", "এই বিশ্লেষণের")],
    "study.planQueries": [("প্রমাণ খোঁজার প্রশ্ন", "উৎস খোঁজার প্রশ্ন")],
    "study.planMinimum": [("পারসোনা", "সিমুলেটেড ক্রেতা")],
    "study.graphEvidence": [("প্রমাণ", "উৎস")],
    "research.node.evidence_analyst": [("প্রমাণ", "উৎস")],
    "research.section.EVIDENCE": [("প্রমাণ", "উৎস")],
    "run.languages": [("রানের ভাষা", "বিশ্লেষণের ভাষা")],
    "core.citation.syntheticDisclosure": [("সিন্থেটিক ব্যক্তিত্ব তৈরি করেছে", "সিমুলেটেড ক্রেতা তৈরি করেছে")],
    "core.claim.syntheticDisclosure": [("তৈরি করা ব্যক্তিত্বের দাবি", "তৈরি করা ক্রেতার দাবি")],
    "core.gallery.filterEvidence": [("প্রমাণ", "উৎস")],
    "journey.brief": [("সারসংক্ষেপ পড়ুন", "সিদ্ধান্তের সারসংক্ষেপ পড়ুন")],
    "nextStep.approveHelp": [("রান শুরু হওয়ার আগে", "বিশ্লেষণ শুরু হওয়ার আগে")],
    "nextStep.completeHelp": [("সারসংক্ষেপ প্রকাশিত হয়েছে", "সিদ্ধান্তের সারসংক্ষেপ প্রকাশিত হয়েছে")],
}

KEY_LINE = re.compile(r'^(\s*)(?:"([^"]+)"|\'([^\']+)\'):\s*(?:"(.*)"|\'(.*)\'),?\s*$')


def apply(path: Path, table: dict[str, list[tuple[str, str]]]) -> int:
    lines = path.read_text(encoding="utf-8").split("\n")
    changed = 0
    for index, line in enumerate(lines):
        match = KEY_LINE.match(line)
        if not match:
            continue
        key = match.group(2) or match.group(3)
        quote = '"' if match.group(2) else "'"
        value = match.group(4) if match.group(4) is not None else match.group(5)
        pairs = table.get(key)
        if not pairs:
            continue
        updated = value
        for old, new in pairs:
            if old in updated:
                updated = updated.replace(old, new)
        if updated != value:
            lines[index] = f"{match.group(1)}{quote}{key}{quote}: {quote}{updated}{quote},"
            changed += 1
    path.write_text("\n".join(lines), encoding="utf-8", newline="\n")
    return changed


def main() -> None:
    names = ("i18n.ts", "study-messages.ts", "run-messages.ts", "integration-messages.ts", "journey-messages.ts")
    for name in names:
        count = apply(SRC / name, REPLACEMENTS)
        print(f"{name}: {count} values rewritten")
    for name in names:
        count = apply(SRC / name, BANGLA_REPLACEMENTS)
        print(f"{name} (bn): {count} values rewritten")


if __name__ == "__main__":
    main()

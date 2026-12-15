"""Third vocabulary pass: the Bangla values.

Bangla keeps the old words as Bengali nouns, so it needs its own table. The
spec's swap is Study=Decision, Run=Analysis, Plan=Research plan,
Scenario=Option, Evidence=Sources, Persona=Simulated customer,
Brief=Decision brief.

The Bangla words are:
  গবেষণা   study / research   -> সিদ্ধান্ত (decision) where it means "study",
                                গবেষণা where it means "research"
  রান      run                -> বিশ্লেষণ (analysis)
  পরিকল্পনা plan              -> গবেষণা পরিকল্পনা (research plan)
  দৃশ্য     scenario           -> বিকল্প (option)
  প্রমাণ   evidence            -> উৎস (source)
  পারসোনা  persona            -> সিমুলেটেড ক্রেতা (simulated customer)

    python apps/web/scripts/rewrite-vocabulary-pass3.py
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
SRC = ROOT / "apps" / "web" / "src"

# key -> list of (old, new). Longest old first inside each key.
BANGLA_REPLACEMENTS: dict[str, list[tuple[str, str]]] = {
    # --- i18n.ts -------------------------------------------------------
    "brand.tagline": [("সংশ্লিষ্ট প্রমাণসহ", "উদ্ধৃত উৎসসহ")],
    "landing.limitsTitle": [("চাহিদার প্রমাণ নয়", "চাহিদার প্রমাণ নয়")],
    "app.documentTitle": [("গবেষণার সিদ্ধান্তে সহায়তা", "সিদ্ধান্তে সহায়তা")],
    "about.body": [("প্রতিটি দাবি প্রমাণ,", "প্রতিটি দাবি উৎস,")],
    "about.step1": [("এক থেকে তিনটি দৃশ্য দিয়ে", "এক থেকে তিনটি বিকল্প দিয়ে")],
    "about.step2": [("প্রমাণ অনুসন্ধান", "উৎস অনুসন্ধান")],
    "about.step3": [("পারসোনা-উত্তর", "সিমুলেটেড ক্রেতা-উত্তর")],
    "about.type.evidence": [("প্রমাণ", "উৎস")],
    "about.type.synthetic.body": [("অনুকরণভিত্তিক পারসোনা", "অনুকরণভিত্তিক সিমুলেটেড ক্রেতা")],
    "about.type.assumption.body": [("প্রমাণ থেকে আলাদা", "উদ্ধৃত উৎস থেকে আলাদা")],
    "about.limit1": [("পারসোনাগুলো", "সিমুলেটেড ক্রেতারা")],
    "about.limit2": [("ডেমো পারসোনা প্যাক", "ডেমো ক্রেতা প্যাক")],
    # --- study-messages.ts --------------------------------------------
    "study.listHelp": [("নতুন একটি গবেষণা শুরু করুন", "নতুন একটি সিদ্ধান্ত শুরু করুন")],
    "study.unsavedHelp": [("গবেষণার অসংরক্ষিত পরিবর্তনগুলো", "সিদ্ধান্তের অসংরক্ষিত পরিবর্তনগুলো")],
    "study.activeHelp": [
        ("এই গবেষণায় ইতিমধ্যে একটি রান চলছে", "এই সিদ্ধান্তে ইতিমধ্যে একটি বিশ্লেষণ চলছে"),
        ("বর্তমান রান দেখতে পারবেন", "বর্তমান বিশ্লেষণ দেখতে পারবেন"),
    ],
    "study.sourceHelp": [("এই গবেষণায়", "এই সিদ্ধান্তে")],
    "study.sourceSave": [("গবেষণা সংরক্ষণ করুন", "সিদ্ধান্ত সংরক্ষণ করুন")],
    "study.sourceRemoveHelp": [("গবেষণা থেকে", "সিদ্ধান্ত থেকে")],
    "study.planEstimate": [("রানের আনুমানিক ব্যবহার", "বিশ্লেষণের আনুমানিক ব্যবহার")],
    "study.planBudgetHelp": [("রানের সীমা", "বিশ্লেষণের সীমা")],
    "study.planOverBudget": [("রানের বাজেট", "বিশ্লেষণের বাজেট")],
    "study.planRejectHelp": [
        ("প্রমাণ সংগ্রহ ও প্যানেল চালুর আগে রানটি বাতিল হবে",
         "উৎস সংগ্রহ ও প্যানেল চালুর আগে বিশ্লেষণটি বাতিল হবে"),
        ("গবেষণা থেকে নতুন পরিকল্পনা তৈরি করতে পারবেন",
         "সিদ্ধান্ত থেকে নতুন গবেষণা পরিকল্পনা তৈরি করতে পারবেন"),
    ],
    "study.planApproveHelp": [("রান সারিতে যোগ হবে", "বিশ্লেষণ সারিতে যোগ হবে")],
    "study.planInvalid": [("প্রমাণ খোঁজার জন্য", "উৎস খোঁজার জন্য")],
    # --- integration-messages.ts ---------------------------------------
    "error.ACTIVE_RUN_EXISTS": [("একটি রান সক্রিয় আছে", "একটি বিশ্লেষণ সক্রিয় আছে")],
    "studies.startRun": [("গবেষণা গবেষণা পরিকল্পনা", "গবেষণা পরিকল্পনা")],
    "run.timeline": [("রানের ঘটনাবলি", "বিশ্লেষণের ঘটনাবলি")],
    "run.emptyEvidence": [("এই রান থেকে", "এই বিশ্লেষণ থেকে")],
    "event.run.status_changed": [("রানের অবস্থা", "বিশ্লেষণের অবস্থা")],
    "event.evidence.claims_extracted": [("প্রমাণ থেকে", "উৎস থেকে")],
    "event.brief.published": [("গবেষণা সংক্ষিপ্তসার", "সিদ্ধান্তের সংক্ষিপ্তসার")],
    "event.run.completed": [("রান সম্পূর্ণ", "বিশ্লেষণ সম্পূর্ণ")],
    "event.run.failed": [("রান ব্যর্থ", "বিশ্লেষণ ব্যর্থ")],
    "event.run.cancelled": [("রান বাতিল", "বিশ্লেষণ বাতিল")],
    "mode.LIVE": [("লাইভ রান", "লাইভ বিশ্লেষণ")],
    "mode.LOCAL": [("স্থানীয় রান", "স্থানীয় বিশ্লেষণ")],
    "core.citation.chunk": [("প্রমাণের অংশ", "উৎসের অংশ")],
    "core.gallery.intervals": [("ডেমো রান থেকে", "ডেমো বিশ্লেষণ থেকে")],
    "core.gallery.noIntervals": [("এই রানে", "এই বিশ্লেষণে")],
    "core.gallery.runStatuses": [("রানের জীবনচক্রের", "বিশ্লেষণের জীবনচক্রের")],
    "core.gallery.fieldValue": [("ডেলিভারির মূল্য গবেষণা", "ডেলিভারির মূল্য সিদ্ধান্ত")],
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
        count = apply(SRC / name, BANGLA_REPLACEMENTS)
        print(f"{name}: {count} values rewritten")


if __name__ == "__main__":
    main()

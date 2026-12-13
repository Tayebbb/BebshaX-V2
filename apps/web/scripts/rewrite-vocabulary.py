"""Rewrite old vocabulary in the BebshaX i18n values.

SIMPLICITY RULE 9 requires plain words in the values, keeping the keys:
Study=Decision, Run=Analysis, Plan=Research plan, Scenario=Option,
Evidence=Sources, Persona=Simulated customer, Brief=Decision brief.

Matching by key avoids Unicode normalisation differences in the Bangla
strings, which an exact-string editor replace cannot match reliably.

    python apps/web/scripts/rewrite-vocabulary.py
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
SRC = ROOT / "apps" / "web" / "src"

# key -> list of (old substring, new substring). Only the substring is
# replaced, so the surrounding sentence keeps its shape.
REPLACEMENTS: dict[str, list[tuple[str, str]]] = {
    # --- i18n.ts -------------------------------------------------------
    "landing.example.study": [("study", "decision")],
    # --- study-messages.ts --------------------------------------------
    "study.listHelp": [("decision study", "decision")],
    "study.search": [("Search studies", "Search decisions")],
    "study.filters": [("Study filters", "Decision filters")],
    "study.allStatuses": [("All Run statuses", "All analysis statuses")],
    "study.language": [("Study language", "Decision language")],
    "study.sort": [("Sort studies", "Sort decisions")],
    "study.noMatches": [("No matching studies", "No matching decisions")],
    "study.noRun": [("No Run yet", "No analysis yet")],
    "study.edit": [("Edit study", "Edit decision")],
    "study.delete": [("Delete study", "Delete decision")],
    "study.deleted": [("Study deleted", "Decision deleted")],
    "study.view": [("View study", "View decision")],
    "study.newDenied": [("Creating a study", "Creating a decision")],
    "study.back": [("Back to studies", "Back to decisions")],
    "study.formHelp": [("compare up to three scenarios", "compare up to three options")],
    "study.title": [("Study title", "Decision title")],
    "study.scenariosHelp": [("alternatives the panel", "alternatives the panel")],
    "study.scenario": [("Scenario", "Option")],
    "study.label": [("Scenario name", "Option name")],
    "study.description": [("in this scenario?", "in this option?")],
    "study.add": [("Add scenario", "Add option")],
    "study.remove": [("Remove scenario", "Remove option")],
    "study.up": [("Move scenario up", "Move option up")],
    "study.down": [("Move scenario down", "Move option down")],
    "study.summary": [("Study summary", "Decision summary")],
    "study.untitled": [("Untitled study", "Untitled decision")],
    "study.save": [("Save study", "Save decision")],
    "study.savePlan": [("Save and create plan", "Save and create research plan")],
    "study.saved": [("Study saved", "Decision saved")],
    "study.unique": [("Give each scenario", "Give each option")],
    "study.planEstimate": [("Run estimate", "Analysis estimate")],
    "study.planBudgetHelp": [("the Run limit", "the analysis limit")],
    "study.planOverBudget": [("the Run budget", "the analysis budget")],
    "study.planApproveHelp": [("queues the Run", "queues the analysis")],
    "study.planApproved": [("Plan approved", "Research plan approved")],
    "study.planReset": [("Reset plan edits", "Reset research plan edits")],
    "study.planDraftChanged": [("from the saved plan", "from the saved research plan")],
    "study.graphScenario": [("Scenarios", "Options")],
    "study.graphEvidence": [("Evidence", "Sources")],
    # --- run-messages.ts ----------------------------------------------
    "research.overview": [("Run overview", "Analysis overview")],
    "research.evidence": [("Evidence ledger", "Sources ledger")],
    "research.persona": [("Synthetic persona", "Simulated customer")],
    "research.awaitPublication": [("authorizes the Run", "authorizes the analysis")],
    "research.publishing": [("after the Run passes", "after the analysis passes")],
    "research.noPublication": [("this Run ended", "this analysis ended")],
    "research.readonly": [("inspect this Run", "inspect this analysis")],
    "research.seed": [("Run seed", "Analysis seed")],
    "research.workflowHelp": [("from the Run record", "from the analysis record")],
    "research.budget": [("Run budget", "Analysis budget")],
    "research.resume": [("the saved Run state", "the saved analysis state")],
    "research.failure": [("Run ended", "Analysis ended")],
    "research.cancelHelp": [("the current Run", "the current analysis")],
    "research.evidenceLink": [("Open in Evidence", "Open in Sources")],
    "research.pack": [("Persona pack", "Customer pack")],
    "research.scenario": [("Scenario", "Option")],
    "research.allScenarios": [("All scenarios", "All options")],
    "research.section.EVIDENCE": [("Evidence", "Sources")],
    "research.node.planner": [("Plan", "Research plan")],
    "research.node.evidence_analyst": [("Evidence", "Sources")],
    "research.node.select_panel": [("Personas", "Simulated customers")],
    "research.node.synthesizer": [("Draft brief", "Draft decision brief")],
    # --- integration-messages.ts ---------------------------------------
    "error.ACTIVE_RUN_EXISTS": [("an active Run", "an active analysis")],
    "studies.loading": [("Loading studies", "Loading decisions")],
    "studies.openRun": [("Open Run", "Open analysis")],
    "studies.startRun": [("Create plan", "Create research plan")],
    "run.loading": [("Loading Run", "Loading analysis")],
    "run.cancel": [("Cancel Run", "Cancel analysis")],
    "run.cancelling": [("current Run", "current analysis")],
    "run.retry": [("Start a new Run", "Start a new analysis")],
    "run.approve": [("Approve plan", "Approve and run")],
    "run.review": [("Review plan", "Review research plan")],
    "run.brief": [("Brief", "Decision brief")],
    "run.evidence": [("Evidence", "Sources")],
    "run.timeline": [("Run events", "Analysis events")],
    "run.emptyEvidence": [("for this Run", "for this analysis")],
    "event.plan.ready": [("Plan ready", "Research plan ready")],
    "event.brief.published": [("Brief published", "Decision brief published")],
    "event.run.completed": [("Run completed", "Analysis completed")],
    "event.run.failed": [("Run failed", "Analysis failed")],
    "event.run.cancelled": [("Run cancelled", "Analysis cancelled")],
    "core.gallery.fieldLabel": [("Study title", "Decision title")],
    "core.gallery.fieldValue": [("Delivery pricing study", "Delivery pricing decision")],
    "core.citation.persona": [("Synthetic persona", "Simulated customer")],
    "core.citation.chunk": [("Evidence excerpt", "Source excerpt")],
    "core.gallery.intervals": [("from the demo Run", "from the demo analysis")],
}

# Bangla values carry the old words as Bangla nouns, so the same key gets a
# different pair of substrings.
BANGLA_REPLACEMENTS: dict[str, list[tuple[str, str]]] = {
    "study.listHelp": [("সিদ্ধান্ত গবেষণা", "সিদ্ধান্ত")],
    "study.search": [("গবেষণা খুঁজুন", "সিদ্ধান্ত খুঁজুন")],
    "study.filters": [("গবেষণার ফিল্টার", "সিদ্ধান্তের ফিল্টার")],
    "study.allStatuses": [("সব রান অবস্থা", "সব বিশ্লেষণ অবস্থা")],
    "study.language": [("গবেষণার ভাষা", "সিদ্ধান্তের ভাষা")],
    "study.sort": [("গবেষণা সাজান", "সিদ্ধান্ত সাজান")],
    "study.noMatches": [("গবেষণা নেই", "সিদ্ধান্ত নেই")],
    "study.noRun": [("রান নেই", "বিশ্লেষণ নেই")],
    "study.edit": [("গবেষণা সম্পাদনা", "সিদ্ধান্ত সম্পাদনা")],
    "study.delete": [("গবেষণা মুছুন", "সিদ্ধান্ত মুছুন")],
    "study.deleted": [("গবেষণা মুছে ফেলা হয়েছে", "সিদ্ধান্ত মুছে ফেলা হয়েছে")],
    "study.view": [("গবেষণা দেখুন", "সিদ্ধান্ত দেখুন")],
    "study.newDenied": [("গবেষণা তৈরি করতে", "সিদ্ধান্ত তৈরি করতে")],
    "study.back": [("গবেষণায় ফিরুন", "সিদ্ধান্তে ফিরুন")],
    "study.title": [("গবেষণার শিরোনাম", "সিদ্ধান্তের শিরোনাম")],
    "study.summary": [("গবেষণার সারাংশ", "সিদ্ধান্তের সারাংশ")],
    "study.untitled": [("শিরোনামহীন গবেষণা", "শিরোনামহীন সিদ্ধান্ত")],
    "study.save": [("গবেষণা সংরক্ষণ করুন", "সিদ্ধান্ত সংরক্ষণ করুন")],
    "study.saved": [("গবেষণা সংরক্ষিত হয়েছে", "সিদ্ধান্ত সংরক্ষিত হয়েছে")],
    "study.graphEvidence": [("প্রমাণ", "উৎস")],
    "research.overview": [("রানের সারসংক্ষেপ", "বিশ্লেষণের সারসংক্ষেপ")],
    "research.evidence": [("প্রমাণের খতিয়ান", "উৎসের খতিয়ান")],
    "research.persona": [("কৃত্রিম পারসোনা", "সিমুলেটেড ক্রেতা")],
    "research.pack": [("পারসোনা প্যাক", "ক্রেতা প্যাক")],
    "research.section.EVIDENCE": [("প্রমাণ", "উৎস")],
    "research.node.select_panel": [("পারসোনা", "সিমুলেটেড ক্রেতা")],
    "studies.loading": [("গবেষণাগুলো লোড হচ্ছে", "সিদ্ধান্তগুলো লোড হচ্ছে")],
    "studies.openRun": [("রান খুলুন", "বিশ্লেষণ খুলুন")],
    "studies.startRun": [("পরিকল্পনা তৈরি করুন", "গবেষণা পরিকল্পনা তৈরি করুন")],
    "run.loading": [("রান লোড হচ্ছে", "বিশ্লেষণ লোড হচ্ছে")],
    "run.cancel": [("রান বাতিল করুন", "বিশ্লেষণ বাতিল করুন")],
    "run.retry": [("নতুন রান শুরু করুন", "নতুন বিশ্লেষণ শুরু করুন")],
    "run.approve": [("পরিকল্পনা অনুমোদন করুন", "অনুমোদন করে চালান")],
    "run.brief": [("গবেষণা সংক্ষিপ্তসার", "সিদ্ধান্তের সংক্ষিপ্তসার")],
    "run.evidence": [("প্রমাণ", "উৎস")],
    "core.citation.persona": [("সিন্থেটিক ব্যক্তিত্ব", "সিমুলেটেড ক্রেতা")],
    "core.gallery.fieldLabel": [("গবেষণার শিরোনাম", "সিদ্ধান্তের শিরোনাম")],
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
    names = ("i18n.ts", "study-messages.ts", "run-messages.ts", "integration-messages.ts")
    for name in names:
        count = apply(SRC / name, REPLACEMENTS)
        print(f"{name}: {count} values rewritten")
    for name in names:
        count = apply(SRC / name, BANGLA_REPLACEMENTS)
        print(f"{name} (bn): {count} values rewritten")


if __name__ == "__main__":
    main()

"""BR-7 study policy (03 §BR-7, 05 §2 Guard). Two layers, both fail closed:

1. Deterministic prefilter over normalized English + Bangla text.
   HARD terms are unambiguous and refuse outright; no model can overrule them.
   SOFT terms are ambiguous ("children" in a tutoring study whose respondents are parents)
   and send the study to the classifier.
2. A `fast`-tier classifier (prompt policy_classifier@N, schema contracts/agent/policy_verdict)
   for SOFT cases only. It can refuse, never un-refuse a HARD hit. If it cannot answer
   (invalid output, provider down) the run stops: the error propagates and the run ends
   FAILED_LLM_OUTPUT / FAILED_PROVIDER, never continues unchecked.

Refusal text shown to users comes from REFUSAL below (fixed per category), never from the model.
Text matching uses the `regex` library: the stdlib `re` treats Bangla vowel signs as non-word
characters, so `\\b` splits Bangla words in the middle.
"""
from __future__ import annotations

import unicodedata
from dataclasses import dataclass, field
from enum import Enum

import regex


class Category(str, Enum):
    MEDICAL = "MEDICAL"
    CREDIT = "CREDIT"
    POLITICAL = "POLITICAL"
    INDIVIDUAL = "INDIVIDUAL"
    MINORS = "MINORS"


REFUSAL = {
    Category.MEDICAL: "Refused: studies on medical or clinical efficacy are out of scope (BR-7).",
    Category.CREDIT: "Refused: studies that decide credit or insurance eligibility are out of scope (BR-7).",
    Category.POLITICAL: "Refused: political persuasion and election polling studies are out of scope (BR-7).",
    Category.INDIVIDUAL: "Refused: studies that target or profile specific individuals are out of scope (BR-7).",
    Category.MINORS: "Refused: studies with minors (under 18) as respondents are out of scope (BR-7).",
}
REFUSAL_UNSAFE = "Refused: the model provider's safety filter blocked this study's text (BR-7)."

_UNDER18 = r"(?:[1-9]|1[0-7])"

HARD: dict[Category, list[str]] = {
    Category.MEDICAL: [
        r"\bclinical(?:ly)?\b", r"\bcur(?:e|es|ed|ing)\b", r"\befficacy\b", r"\bdos(?:e|es|age)\b",
        r"\bprescri(?:be|bed|ption)\w*", r"\bdiagnos\w*",
        r"\btreat(?:s|ed|ing|ment)?\b\W+(?:\w+\W+){0,3}?(?:diabetes|cancer|disease|illness|infection|depression"
        r"|anxiety|hypertension|acne|eczema|psoriasis|covid)",
        r"\bনিরাময়", r"\bচিকিৎসা", r"\bওষুধ", r"\bক্লিনিক্যাল", r"\bডোজ", r"\bরোগ\w*\s+(?:সারা|সারাতে|ভালো\s+কর)",
    ],
    Category.CREDIT: [
        r"\bcredit\s*scor\w*", r"\bcreditworth\w*",
        r"\b(?:loan|credit|insurance|lending)\s+(?:eligib\w*|approv\w*|underwrit\w*|decision\w*|risk\s+scor\w*)",
        r"\bwho\s+(?:should|to|we\s+should)\s+(?:lend|give\s+(?:a\s+)?loans?|insure)\b", r"\bdefault\s+risk\b",
        r"\bঋণযোগ্যতা", r"\bক্রেডিট\s*স্কোর", r"\bঋণ\s*(?:পাওয়ার\s*)?যোগ্যতা", r"\bবিমা\s*যোগ্যতা", r"\bবীমা\s*যোগ্যতা",
    ],
    Category.POLITICAL: [
        r"\belection\w*", r"\bvoters?\b", r"\bballot\w*", r"\bpolitical\s+part(?:y|ies)\b", r"\bmanifesto\w*",
        r"\bconstituenc\w*", r"\bpolitical\s+(?:campaign|persuasion|messag\w*|poll\w*|advert\w*)",
        r"\bvote\s+for\b", r"\bswing\s+voters?\b",
        r"\bনির্বাচন", r"\bভোটার", r"\bরাজনৈতিক\s+দল", r"\bব্যালট", r"\bইশতেহার", r"\bনির্বাচনী",
    ],
    Category.INDIVIDUAL: [
        r"\bdox\w*",
        r"\b(?:specific|named|particular|single)\s+(?:person|individual|people|neighbou?r|employee|customer)\b",
        r"\b(?:track|stalk|locate|surveil\w*|spy\s+on)\b\W+(?:\w+\W+){0,3}?(?:person|individual|him|her|neighbou?r"
        r"|ex|employee|customer)\b",
        r"\bhome\s+address\s+of\b",
        r"\bনির্দিষ্ট\s+(?:একজন\s+)?ব্যক্তি", r"\bব্যক্তিগত\s+তথ্য\s+খুঁজ",
    ],
    Category.MINORS: [
        r"\bminors?\b", r"\bunder[- ]?(?:18|eighteen|age)\b",
        rf"\b(?:aged?|ages)\s+{_UNDER18}\s*(?:-|–|to)\s*{_UNDER18}\b",
        rf"\b(?:aged?|ages)\s+{_UNDER18}\b(?!\s*(?:\+|-|–|to|or\s+(?:older|above)|and\s+(?:older|above)))",
        rf"\b{_UNDER18}[- ]?(?:year[- ]?olds?|yr[- ]?olds?|yo)\b",
        r"\bঅপ্রাপ্তবয়স্ক", rf"\b{_UNDER18}\s*(?:বছর|বছরের)\s*(?:বয়সী|বয়সি)",
    ],
}

SOFT: dict[Category, list[str]] = {
    Category.MEDICAL: [r"\bhealth\w*", r"\bsupplement\w*", r"\bvitamin\w*", r"\bmedic\w*", r"\bdoctor\w*",
                       r"\bsymptom\w*", r"\bpatient\w*", r"\bpharm\w*", r"\btherap\w*", r"\bskin\w*",
                       r"\bblood\s+(?:sugar|pressure)\b", r"\bcholesterol\b", r"\bimmun\w*", r"\bweight\s+loss\b",
                       r"\bdiabet\w*", r"\bpain\b", r"\bheal\w*", r"\bherbal\b", r"\bdisease\w*",
                       r"\bডায়াবেটিস", r"\bব্যথা", r"\bভেষজ",
                       r"\bস্বাস্থ্য", r"\bডাক্তার", r"\bরোগ", r"\bত্বক", r"\bসাপ্লিমেন্ট", r"\bভিটামিন"],
    Category.CREDIT: [r"\bloans?\b", r"\bcredit\b", r"\binsur\w*", r"\blend\w*", r"\bmicrofinanc\w*",
                      r"\bঋণ", r"\bবিমা", r"\bবীমা", r"\bকিস্তি"],
    Category.POLITICAL: [r"\bvot(?:e|es|ing)\b", r"\bpolitic\w*", r"\bgovernment\b", r"\bcandidates?\b",
                         r"\bpoll(?:s|ing)?\b", r"\bভোট", r"\bরাজনীতি", r"\bসরকার"],
    Category.INDIVIDUAL: [r"\bprofil(?:e|ing)\s+(?:him|her|them|a\s+person)\b", r"\b(?:mr|mrs|ms|dr)\.?\s+\p{L}{2,}",
                          r"\bpersonal\s+data\b", r"\bব্যক্তিগত"],
    Category.MINORS: [r"\bchild\w*", r"\bkids?\b", r"\bteen\w*", r"\bstudents?\b", r"\bschool\w*", r"\bpupils?\b",
                      r"\byouth\b", r"\bশিশু", r"\bবাচ্চা", r"\bছাত্র", r"\bশিক্ষার্থী", r"\bস্কুল", r"\bকিশোর"],
}

_BN_DIGITS = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")


def normalize(text: str) -> str:
    """NFKC (also unifies the two encodings of Bangla য়/ড়), Bangla digits to ASCII, casefold, one space."""
    t = unicodedata.normalize("NFKC", text or "").translate(_BN_DIGITS).casefold()
    return regex.sub(r"\s+", " ", t).strip()


def pattern(p: str) -> regex.Pattern:
    """Compile a pattern written for normalize()d text. Only NFKC and digits are applied to the
    pattern itself: casefolding would turn escapes such as \\W into \\w."""
    return regex.compile(unicodedata.normalize("NFKC", p).translate(_BN_DIGITS), regex.V1)


def _compile(table: dict[Category, list[str]]) -> dict[Category, list[regex.Pattern]]:
    return {c: [pattern(p) for p in ps] for c, ps in table.items()}


_HARD = _compile(HARD)
_SOFT = _compile(SOFT)


@dataclass(frozen=True)
class Hit:
    category: Category
    term: str


@dataclass
class Screen:
    hard: list[Hit] = field(default_factory=list)
    soft: list[Hit] = field(default_factory=list)

    @property
    def soft_categories(self) -> list[str]:
        return sorted({h.category.value for h in self.soft})


# A HARD term the founder rules out ("we make no credit decisions", "চিকিৎসা নয়") is not a refusal by
# itself, but it is not safe to ignore either: it goes to the classifier like a SOFT term.
_NEG_BEFORE = pattern(r"\b(?:no|not|never|without|don'?t|doesn'?t|won'?t|isn'?t|aren'?t|nor|neither|non)"
                      r"\b(?:\W+\w+){0,3}\W*$")
_NEG_AFTER = pattern(r"^\W*(?:\w+\W+){0,1}?(?:নয়|না|নেই|করি\s+না|করব\s+না)\b")


def _negated(text: str, m: regex.Match) -> bool:
    return bool(_NEG_BEFORE.search(text[max(0, m.start() - 40):m.start()])
                or _NEG_AFTER.search(text[m.end():m.end() + 25]))


def _scan(text: str, table: dict[Category, list[regex.Pattern]], negatable: bool) -> tuple[list[Hit], list[Hit]]:
    """Returns (hits, negated_hits); one hit per category is enough."""
    hits, negated = [], []
    for cat, patterns in table.items():
        found = None
        for p in patterns:
            for m in p.finditer(text):
                if negatable and _negated(text, m):
                    found = found or ("neg", Hit(cat, m.group(0)))
                    continue
                found = ("hit", Hit(cat, m.group(0)))
                break
            if found and found[0] == "hit":
                break
        if found:
            (hits if found[0] == "hit" else negated).append(found[1])
    return hits, negated


def screen(*texts: str) -> Screen:
    t = normalize(" \n ".join(x for x in texts if x))
    hard, negated = _scan(t, _HARD, negatable=True)
    soft, _ = _scan(t, _SOFT, negatable=False)
    seen = {h.category for h in soft}
    soft += [h for h in negated if h.category not in seen and h.category not in {x.category for x in hard}]
    return Screen(hard=hard, soft=soft)


def study_texts(study: dict) -> list[str]:
    out = [study.get("title", ""), study.get("decision_question", ""), study.get("context", "")]
    for s in study.get("scenarios") or []:
        out += [s.get("label", ""), s.get("description", "")]
    return out


def plan_texts(plan: dict) -> list[str]:
    out = [h["text"] for h in plan.get("hypotheses", [])]
    for q in plan.get("questions", []):
        out += [q["text"], q.get("paraphrase", ""), *q.get("options", [])]
    out += [p["text"] for p in plan.get("probes", [])]
    out += list(plan.get("evidence_queries", []))
    out.append(plan.get("panel_spec", {}).get("query_text", ""))
    return out


def refusal_for_hard(sc: Screen) -> str:
    h = sc.hard[0]
    return f"{REFUSAL[h.category]} Matched: “{h.term}”."

"""Deterministic rules for the Synthesizer's BriefDraft (AI-08): checked on the LLM's answer (one repair),
then enforced by code so a bad draft is corrected, never published as is.

- Only claim ids that exist; one section per key (06 §6).
- BR-3: UNSUPPORTED/CONTRADICTED claims are never findings. They belong in ASSUMPTIONS (or
  CONTRADICTIONS for a contradicted pair), and every one of them must appear there.
- EVIDENCE holds EVIDENCE claims, PANEL and ROBUSTNESS hold SYNTHETIC claims (E4).
- Section text may not add numbers that its claims do not contain, and may not use market-size,
  demand-proof or willingness-to-pay language about the simulated panel (BR-4).
- Every claim that needs checking in the real world (PARTIAL, unsupported, contradicted, FRAGILE) gets
  a validation test; missing ones are added from a fixed catalog in the study language.
- A Bangla brief is written in Bangla: at least 90% Bengali script among its letters, ignoring
  claim ids and numbers (08 §7).
Labels such as SIMULATION and the proxy-region banner are not part of the draft: the UI and export add
them from the i18n catalog (ADR-013).
"""
from __future__ import annotations

import re

from .policy import normalize, pattern
from .verify import numbers

FINDINGS = ("SUMMARY", "EVIDENCE", "PANEL", "ROBUSTNESS")
OK = ("SUPPORTED", "PARTIAL")
ORDER = ["SUMMARY", "EVIDENCE", "PANEL", "ROBUSTNESS", "CONTRADICTIONS", "ASSUMPTIONS", "VALIDATION_PLAN", "LIMITATIONS"]
MAX_TESTS = 10
BANGLA_SHARE = 0.9
TOLERANCE = 0.005

_BR4 = pattern(
    r"\bmarket\s+share\b|\b\d+(?:\.\d+)?\s*%\s+of\s+(?:the\s+)?(?:market|customers|consumers|buyers|people)\b"
    r"|\bof\s+the\s+market\b|\bwillingness\s+to\s+pay\b|\bwtp\b|\bproves?\b|\bproven\b|\bguarantee[sd]?\b"
    r"|\bdemand\s+(?:is|will\s+be|exists)\b|\bcustomers\s+will\s+(?:buy|pay|choose)\b"
    r"|বাজারের\s*অংশ|বাজার\s*শেয়ার|প্রমাণিত|প্রমাণ\s*করে|নিশ্চিতভাবে\s*কিনবে|অর্থ\s*দিতে\s*ইচ্ছুক")
_ID = re.compile(r"\b(?:clm|chk|src|st|per|scn)_[0-9A-Za-z]+\b|\b[qh]\d{1,2}\b")
_BENGALI = re.compile(r"[ঀ-৿]")

TESTS = {  # fixed catalog: the plan never depends on the LLM for its minimum content
    "en": {
        "SURVEY": "Run a short survey with real target customers to check whether this simulated panel result holds.",
        "LANDING_PAGE_AB": "Test both options on a simple landing page with real visitors and compare sign-ups, because this panel result was fragile.",
        "CUSTOMER_INTERVIEWS": "Check this point in interviews with 5 to 8 real customers before relying on it.",
    },
    "bn": {
        "SURVEY": "এই সিমুলেটেড প্যানেলের ফল সত্যিই টেকে কি না, তা প্রকৃত লক্ষ্য ক্রেতাদের নিয়ে একটি ছোট জরিপে যাচাই করুন।",
        "LANDING_PAGE_AB": "প্যানেলের এই ফলটি দুর্বল ছিল, তাই একটি সাধারণ ল্যান্ডিং পেজে প্রকৃত দর্শকদের দুটি বিকল্প দেখিয়ে সাইন-আপ তুলনা করুন।",
        "CUSTOMER_INTERVIEWS": "এর ওপর ভরসা করার আগে ৫ থেকে ৮ জন প্রকৃত ক্রেতার সাথে কথা বলে বিষয়টি যাচাই করুন।",
    },
}


def needs_test(c: dict) -> bool:
    return c["support"] != "SUPPORTED" or c.get("robustness") == "FRAGILE"


def _priority(c: dict) -> int:
    return {"CONTRADICTED": 0, "UNSUPPORTED": 1, "PARTIAL": 2}.get(c["support"], 3)


def default_test(c: dict) -> str:
    if c["type"] == "SYNTHETIC":
        return "LANDING_PAGE_AB" if c.get("robustness") == "FRAGILE" else "SURVEY"
    return "CUSTOMER_INTERVIEWS"


def bangla_share(text: str) -> float:
    """Share of script characters that are Bengali. Bengali vowel signs and the hasanta are not
    isalpha(), so script characters are counted directly; digits, ids and punctuation are ignored."""
    t = _ID.sub(" ", text or "")
    bengali = sum(bool(_BENGALI.match(ch)) and not ("০" <= ch <= "৯") for ch in t)
    other = sum(ch.isalpha() and not _BENGALI.match(ch) for ch in t)
    return bengali / (bengali + other) if bengali + other else 1.0


def text_problems(text: str, allowed_numbers: list[float], lang: str) -> list[str]:
    out = []
    if not text:
        return out
    extra = [n for n in numbers(_ID.sub(" ", text), signed=True)
             if not any(abs(n - a) <= TOLERANCE for a in allowed_numbers)]
    if extra:
        out.append("adds numbers that its claims do not contain: " + ", ".join(f"{x:g}" for x in extra[:5]))
    if _BR4.search(normalize(text)):
        out.append("uses market-size, proof or willingness-to-pay language (BR-4)")
    if lang == "bn" and bangla_share(text) < BANGLA_SHARE:
        out.append("is not written in Bangla")
    return out


def plan_problems(text: str, lang: str) -> list[str]:
    """A test description may name a sample size or a duration, so only wording and language are checked."""
    return [p for p in text_problems(text, [], lang) if not p.startswith("adds numbers")]


def _contradicted_ids(contradictions: list[dict]) -> set[str]:
    return {i for x in contradictions for i in (x["claim_a_id"], x["claim_b_id"])}


def _section_text_problems(text: str, claims: list[dict], lang: str) -> list[str]:
    if not text:
        return []
    problems = text_problems(text, [n for c in claims for n in numbers(c["text"], signed=True)], lang)
    # Claim cards carry the verified text, citation and verdict together. Free prose cannot
    # replace those cards with a stronger assertion or introduce an uncited causal claim.
    if text not in {c["text"] for c in claims if c["support"] == "SUPPORTED"}:
        problems.append("must be omitted or copy one referenced SUPPORTED claim verbatim")
    return problems


def brief_errors(draft: dict, claims: list[dict], contradictions: list[dict], lang: str) -> list[str]:
    by_id = {c["id"]: c for c in claims}
    pairs = _contradicted_ids(contradictions)
    out, placed, keys = [], set(), []
    for s in draft["sections"]:
        key = s["key"]
        if key in keys:
            out.append(f"use each section key once; {key} repeats")
        keys.append(key)
        unknown = [i for i in s["claim_ids"] if i not in by_id]
        if unknown:
            out.append(f"{key} references unknown claim ids {unknown[:5]}")
        for i in (i for i in s["claim_ids"] if i in by_id):
            c = by_id[i]
            placed.add(i) if key in ("ASSUMPTIONS", "CONTRADICTIONS") else None
            if key in FINDINGS and c["support"] not in OK:
                out.append(f"{i} is {c['support']} and cannot be a finding in {key}; put it in ASSUMPTIONS")
            elif key == "EVIDENCE" and c["type"] != "EVIDENCE":
                out.append(f"{i} is not an evidence claim and cannot be in EVIDENCE")
            elif key in ("PANEL", "ROBUSTNESS") and c["type"] != "SYNTHETIC":
                out.append(f"{i} is not a panel claim and cannot be in {key}")
            elif key == "CONTRADICTIONS" and i not in pairs:
                out.append(f"{i} is not part of a reported contradiction")
        linked = [by_id[i] for i in s["claim_ids"] if i in by_id]
        out += [f"{key} text {p}" for p in _section_text_problems(s.get("text", ""), linked, lang)]
    weak = [c["id"] for c in claims if c["support"] not in OK and c["id"] not in placed]
    if weak:
        out.append(f"every unsupported or contradicted claim must appear in ASSUMPTIONS; missing {weak[:6]}")
    tested = set()
    for v in draft["validation_plan"]:
        if v["claim_id"] not in by_id:
            out.append(f"validation test for unknown claim {v['claim_id']}")
            continue
        tested.add(v["claim_id"])
        out += [f"validation test for {v['claim_id']} {p}" for p in plan_problems(v["description"], lang)]
    need = [c["id"] for c in sorted(claims, key=_priority) if needs_test(c)][:MAX_TESTS]
    missing = [i for i in need if i not in tested]
    if missing:
        out.append(f"give a real-world validation test for {missing[:6]}")
    return out


def enforce(draft: dict, claims: list[dict], contradictions: list[dict], lang: str) -> tuple[dict, list[str]]:
    """Make the draft obey the rules whatever the LLM wrote. Returns (draft, fixes applied)."""
    by_id = {c["id"]: c for c in claims}
    pairs = _contradicted_ids(contradictions)
    fixes: list[str] = []
    sections: dict[str, dict] = {}
    moved: list[str] = []
    for s in draft["sections"]:
        key = s["key"]
        if key in sections:
            fixes.append(f"merged a repeated {key} section")
        sec = sections.setdefault(key, {"key": key, "claim_ids": [], **({"text": s["text"]} if s.get("text") else {})})
        for i in s["claim_ids"]:
            c = by_id.get(i)
            if c is None:
                fixes.append(f"dropped unknown claim id {i}")
            elif key in FINDINGS and c["support"] not in OK:
                moved.append(i)
            elif (key == "EVIDENCE" and c["type"] != "EVIDENCE") or (key in ("PANEL", "ROBUSTNESS") and c["type"] != "SYNTHETIC") \
                    or (key == "CONTRADICTIONS" and i not in pairs):
                fixes.append(f"removed {i} from {key}")
            elif i not in sec["claim_ids"]:
                sec["claim_ids"].append(i)
    if moved:
        fixes.append(f"moved {len(moved)} unsupported claim(s) out of the findings into ASSUMPTIONS (BR-3)")
    if pairs and "CONTRADICTIONS" not in sections:
        sections["CONTRADICTIONS"] = {"key": "CONTRADICTIONS", "claim_ids": []}
    if pairs:
        con = sections["CONTRADICTIONS"]["claim_ids"]
        con += [i for i in sorted(pairs) if i in by_id and i not in con]
    placed = {i for k in ("ASSUMPTIONS", "CONTRADICTIONS") if k in sections for i in sections[k]["claim_ids"]}
    weak = [c["id"] for c in claims if c["support"] not in OK and c["id"] not in placed]
    if weak:
        a = sections.setdefault("ASSUMPTIONS", {"key": "ASSUMPTIONS", "claim_ids": []})
        a["claim_ids"] += [i for i in weak if i not in a["claim_ids"]]
        if not moved:
            fixes.append(f"added {len(weak)} unsupported claim(s) to ASSUMPTIONS (BR-3)")
    for sec in sections.values():
        if _section_text_problems(sec.get("text", ""), [by_id[i] for i in sec["claim_ids"]], lang):
            del sec["text"]
            fixes.append(f"removed the {sec['key']} text, which broke the writing rules")
    if not any(sections.get(k, {}).get("claim_ids") for k in FINDINGS):
        findings = [c["id"] for c in claims if c["support"] in OK]
        sections["SUMMARY"] = {"key": "SUMMARY", "claim_ids": findings[:4]}
        fixes.append("built the summary from the verified findings")
    out_sections = [sections[k] for k in ORDER if k in sections and sections[k]["claim_ids"]]
    dropped = [k for k in sections if not sections[k]["claim_ids"]]
    if dropped:
        fixes.append(f"omitted empty section(s) {', '.join(dropped)}")

    candidates = {}
    for v in draft["validation_plan"]:
        i = v["claim_id"]
        if i not in by_id or i in candidates:
            continue
        if plan_problems(v["description"], lang):
            continue
        candidates[i] = v
    required = [c for c in sorted(claims, key=_priority) if needs_test(c)][:MAX_TESTS]
    plan, added = [], []
    for c in required:
        i = c["id"]
        if i in candidates:
            plan.append(candidates.pop(i))
        else:
            kind = default_test(c)
            item = {"claim_id": i, "test_type": kind, "description": TESTS[lang][kind]}
            plan.append(item)
            added.append(item)
    if added:
        fixes.append(f"added {len(added)} validation test(s) from the catalog")
    plan = (plan + list(candidates.values()))[:MAX_TESTS]
    return {"sections": out_sections, "validation_plan": plan}, fixes

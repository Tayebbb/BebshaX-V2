"""Deterministic FAKE answers for each LLM role, computed from the request's <inputs>. Used by FAKE
runs (walking skeleton, CI, E2E) and tests. Every answer is valid against the C-02 schemas unless a
knob asks for a failure.
"""
from __future__ import annotations

import json
import re
import zlib
from dataclasses import dataclass, field
from pathlib import Path

from ..llm.providers.fake import FakeProvider
from .nodes._llm import read_inputs

PLAN_FIXTURE = Path(__file__).resolve().parents[4] / "contracts" / "fixtures" / "agent" / "research_plan.bn.json"
_BLOCK = re.compile(r'<untrusted_source id="([^"]+)">\n(.*?)\n</untrusted_source>', re.S)


def _h(*parts: str) -> int:
    return zlib.crc32("|".join(parts).encode("utf-8"))  # stable across processes, unlike hash()


@dataclass
class FakeLLM:
    plan_overrides: dict = field(default_factory=dict)
    bad_citation: bool = True            # one EVIDENCE claim cites a chunk that does not exist
    uncited_claim: bool = True           # one EVIDENCE claim has no citation (dropped by the node)
    invalid_persona: str | None = "per_F007"  # this persona breaks the answer rules (counted invalid)
    gaps_on_first_pass: bool = False     # Critic reports a gap -> one replan
    fragile_question: str | None = "q3"  # REORDER flips this question's direction

    def provider(self) -> FakeProvider:
        return FakeProvider(name="fake", responses={
            "planner": self.planner, "evidence_analyst": self.evidence, "persona_respondent": self.persona,
            "critic": self.critic, "synthesizer": self.synthesizer})

    def planner(self, req) -> dict:
        plan = json.loads(PLAN_FIXTURE.read_text(encoding="utf-8"))
        plan.update(self.plan_overrides)
        return plan

    def evidence(self, req) -> dict:
        blocks = _BLOCK.findall(req.messages[0]["content"])
        lang = read_inputs(req).get("lang", "en")
        claims = []
        for i, (cid, text) in enumerate(blocks):
            quote = text.replace("&#x27;", "'").replace("&quot;", '"').replace("&amp;", "&")[:60]
            claims.append({"ref": f"c{i + 1}", "type": "EVIDENCE", "section": "EVIDENCE",
                           "text": ("উৎস অনুযায়ী: " if lang == "bn" else "According to the source: ") + quote,
                           "citations": [{"target_kind": "CHUNK", "target_id": cid, "quote": quote}]})
        if self.bad_citation:
            claims.append({"ref": f"c{len(claims) + 1}", "type": "EVIDENCE", "section": "EVIDENCE",
                           "text": "Over half of meal subscribers cancel within three months.",
                           "citations": [{"target_kind": "CHUNK", "target_id": "chk_MISSING",
                                          "quote": "churn exceeds half within three months"}]})
        if self.uncited_claim:
            claims.append({"ref": f"c{len(claims) + 1}", "type": "EVIDENCE", "section": "EVIDENCE",
                           "text": "Most office workers prefer home-cooked food.", "citations": []})
        return {"claims": claims}

    def persona(self, req) -> dict:
        inp = read_inputs(req)
        pid = inp["persona"]["persona_id"]
        scenario = inp["scenario"]["label"]
        if pid == self.invalid_persona and scenario.startswith("A"):
            return {"answers": [{"question_id": q["id"], "choice": "?"} for q in inp["questions"]]}
        answers = []
        for q in inp["questions"]:
            h = _h(pid, scenario, q["id"])
            if q["kind"] == "LIKERT5":
                base = 2 + h % 3                       # 2..4
                lift = 1 if scenario.startswith("B") else 0
                if q["id"] == self.fragile_question and _is_reordered(inp):
                    lift = -1
                answers.append({"question_id": q["id"], "likert": max(1, min(5, base + lift))})
            elif q["kind"] == "CHOICE":
                answers.append({"question_id": q["id"], "choice": q["options"][h % len(q["options"])]})
            else:
                answers.append({"question_id": q["id"], "text": "দাম আর পরিচ্ছন্নতা নিয়ে ভাবি।"
                                if inp.get("lang") == "bn" else "I worry about price and hygiene."})
        return {"answers": answers}

    def critic(self, req) -> dict:
        inp = read_inputs(req)
        out = []
        for i, c in enumerate(inp["claims"]):
            if c["deterministic"] == "UNSUPPORTED":
                s, r = "UNSUPPORTED", "Citation did not resolve."
            elif c["type"] == "ASSUMPTION":
                s, r = "UNSUPPORTED", "Assumption without evidence."
            elif i == 1:
                s, r = "PARTIAL", "The source supports a narrower statement."
            else:
                s, r = "SUPPORTED", "The cited text entails the claim."
            out.append({"claim_ref": c["ref"], "support": s, "reason": r, "check": "ENTAILMENT"})
        gaps = []
        if self.gaps_on_first_pass and inp.get("replans_used", 0) == 0 and inp["hypotheses"]:
            gaps = [{"hypothesis_id": inp["hypotheses"][-1]["id"], "missing": "No source on advance payments.",
                     "suggested_query": "advance payment concerns subscription Dhaka"}]
        return {"claims": out, "contradictions": [], "gaps": gaps}

    def synthesizer(self, req) -> dict:
        inp = read_inputs(req)
        bn = inp.get("lang") == "bn"
        ok = [c for c in inp["claims"] if c["support"] in ("SUPPORTED", "PARTIAL")]
        weak = [c for c in inp["claims"] if c not in ok]
        sections = [{"key": "SUMMARY", "claim_ids": [c["id"] for c in ok[:2]],
                     "text": "যাচাই করা দাবিগুলোর সারাংশ।" if bn else "Summary of the verified claims."}]
        ev = [c["id"] for c in ok if c["type"] == "EVIDENCE"]
        syn = [c["id"] for c in ok if c["type"] == "SYNTHETIC"]
        if ev:
            sections.append({"key": "EVIDENCE", "claim_ids": ev})
        if syn:
            sections.append({"key": "PANEL", "claim_ids": syn})
        if weak:
            sections.append({"key": "ASSUMPTIONS", "claim_ids": [c["id"] for c in weak]})
        tests = [c for c in inp["claims"] if c["support"] != "SUPPORTED" or c.get("robustness") == "FRAGILE"][:10]
        plan = [{"claim_id": c["id"], "test_type": "CUSTOMER_INTERVIEWS",
                 "description": "এই দাবিটি ৫ জন প্রকৃত গ্রাহকের সাথে কথা বলে যাচাই করুন।" if bn
                 else "Check this claim in interviews with 5 real customers."} for c in tests]
        return {"sections": sections, "validation_plan": plan}


def _is_reordered(inp: dict) -> bool:
    """REORDER reverses CHOICE options; the fixture plan's q2 options start with the subscription option."""
    for q in inp["questions"]:
        if q["kind"] == "CHOICE":
            return q["options"][0] in ("কোনোটাই না", "None of these")
    return False

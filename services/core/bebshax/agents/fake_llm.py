"""Deterministic FAKE answers for each LLM role, computed from the request's <inputs>. Used by FAKE
runs (walking skeleton, CI, E2E) and tests. Every answer is valid against the C-02 schemas unless a
knob asks for a failure.
"""
from __future__ import annotations

import html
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

    policy_verdict: dict | None = None   # force the classifier's answer; None = the rule below
    search_script: list | None = None    # force the search decisions in order; None = the rule below
    all_invalid: bool = False            # every persona breaks the answer rules (E3)
    out_of_role_persona: str | None = None  # answers "as an AI" first, then fixes it after the repair note
    wrong_age_persona: str | None = None    # keeps stating an age that contradicts its card
    persona_seeds: list = field(default_factory=list)
    synth_reply: object = None              # dict, or callable(inputs) -> dict: force the brief draft
    critic_reply: object = None             # dict, or callable(inputs) -> dict: force the verifier's answer  # (persona_id, scenario, seed) seen, for S2 tests
    interview_reply: object = None          # callable(inputs, question) -> dict: script an interview turn

    def provider(self) -> FakeProvider:
        return FakeProvider(name="fake", responses={
            "policy_classifier": self.policy, "planner": self.planner, "evidence_search": self.search_step, "evidence_analyst": self.evidence,
            "persona_respondent": self.persona, "critic": self.critic, "synthesizer": self.synthesizer,
            "persona_interview": self.interview})

    def policy(self, req) -> dict:
        """Stand-in judgement: refuse when people under 18 are asked directly and no parent is mentioned."""
        if self.policy_verdict is not None:
            return self.policy_verdict
        text = html.unescape(" ".join(t for _, t in _BLOCK.findall(req.messages[0]["content"]))).casefold()
        asks_kids = re.search(r"\b(ask|survey|interview|poll)\w*\s+(\w+\s+){0,3}(pupils|children|kids|students|teen\w*)",
                              text)
        if asks_kids and not re.search(r"parent|অভিভাবক", text):
            return {"decision": "REFUSE", "category": "MINORS", "reason": "Respondents would be under 18."}
        if re.search(r"\b(lowers?|reduces?|controls?)\s+blood\s+(sugar|pressure)", text):
            return {"decision": "REFUSE", "category": "MEDICAL", "reason": "Implies a medical effect."}
        if re.search(r"government's|support the government|political", text):
            return {"decision": "REFUSE", "category": "POLITICAL", "reason": "Political persuasion."}
        if re.search(r"\b(mr|mrs|ms|dr)\.?\s+\w+", text):
            return {"decision": "REFUSE", "category": "INDIVIDUAL", "reason": "Targets a named person."}
        return {"decision": "ALLOW", "category": "NONE", "reason": "An ordinary product decision with adult respondents."}

    def planner(self, req) -> dict:
        inp = read_inputs(req)
        study, lang = inp["study"], inp.get("lang", "en")
        if lang == "bn" and "টিফিন" in study.get("decision_question", ""):
            plan = json.loads(PLAN_FIXTURE.read_text(encoding="utf-8"))  # the demo study keeps its golden plan
        else:
            plan = _template_plan(study, lang)
        plan.update(self.plan_overrides)
        return plan

    def search_step(self, req) -> dict:
        """Stand-in search choice: the suggestions in batches of 3, then FINISH."""
        inp = read_inputs(req)
        done = len(inp["searches_done"])
        if self.search_script is not None:
            idx = int(req.step_key.rsplit("decide", 1)[1])
            return self.search_script[idx] if idx < len(self.search_script) else {
                "action": "FINISH", "queries": [], "reason": "Script finished."}
        todo = [q for q in inp["suggested_queries"] if q not in {s["query"] for s in inp["searches_done"]}]
        if not todo and done:
            return {"action": "FINISH", "queries": [], "reason": "Every hypothesis has a relevant passage."}
        if not todo:
            todo = [h["text"][:120] for h in inp["hypotheses"]]
        return {"action": "SEARCH", "queries": todo[:min(3, inp["searches_left"])],
                "reason": "Searching the planned topics." if not done else "Covering the remaining topics."}

    def evidence(self, req) -> dict:
        blocks = _BLOCK.findall(req.messages[0]["content"])
        lang = read_inputs(req).get("lang", "en")
        claims = []
        for i, (cid, text) in enumerate(blocks):
            passage = re.sub(r"^\[[^\]]*\]\s*", "", html.unescape(text))  # drop the "[source title]" prefix
            quote = passage[:60]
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
        self.persona_seeds.append((pid, scenario, req.seed))
        repaired = any(m["role"] == "user" and "Your previous reply was not valid" in m["content"]
                       for m in req.messages[1:])
        if self.all_invalid or (pid == self.invalid_persona and scenario.startswith("A")):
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
                text = "দাম আর পরিচ্ছন্নতা নিয়ে ভাবি।" if inp.get("lang") == "bn" else "I worry about price and hygiene."
                if pid == self.out_of_role_persona and not repaired:
                    text = "As an AI language model, I have no preference."
                if pid == self.wrong_age_persona:
                    age = inp["persona"]["fields"]["age"]["value"]
                    text = f"I am {age + 20} years old and I worry about price."
                answers.append({"question_id": q["id"], "text": text})
        return {"answers": answers}

    def interview(self, req) -> dict:
        inp = read_inputs(req)
        question = req.messages[0]["content"].split("</inputs>", 1)[-1]
        if callable(self.interview_reply):
            return self.interview_reply(inp, question)
        about, value = next(iter(sorted(inp["facts"].items())), ("age", 30))
        text = "আমি আগের উত্তরেই আছি।" if inp.get("lang") == "bn" else "I stand by what I said in the survey."
        return {"reply": text, "stated_facts": [{"about": about, "value": value}]}

    def critic(self, req) -> dict:
        """Stand-in entailment: the share of the claim's content words found in its cited passages."""
        inp = read_inputs(req)
        if self.critic_reply is not None:
            return self.critic_reply(inp) if callable(self.critic_reply) else self.critic_reply
        passages = {i: html.unescape(t).casefold() for i, t in _BLOCK.findall(req.messages[0]["content"])}
        out = []
        for c in inp["claims"]:
            if not c.get("judge"):
                continue
            body = re.sub(r"^[^:]{1,160}?(states?|অনুযায়ী)\s*:\s*", "", c["text"]).casefold()
            words = [w for w in re.findall(r"\w{4,}", body)]
            cited = " ".join(passages.get(i, "") for i in c["cited_passages"])
            share = sum(w in cited for w in words) / len(words) if words and cited else 0.0
            if c["type"] == "ASSUMPTION" or share < 0.4:
                s, r = "UNSUPPORTED", "The cited passage does not say this."
            elif share < 0.8:
                s, r = "PARTIAL", "The passage supports part of the claim."
            else:
                s, r = "SUPPORTED", "The cited passage states this."
            out.append({"claim_ref": c["ref"], "support": s, "reason": r, "check": "ENTAILMENT"})
        gaps = []
        if self.gaps_on_first_pass and inp.get("replans_used", 0) == 0 and inp["hypotheses"]:
            gaps = [{"hypothesis_id": inp["hypotheses"][-1]["id"], "missing": "No source on advance payments.",
                     "suggested_query": "advance payment concerns subscription Dhaka"}]
        return {"claims": out, "contradictions": [], "gaps": gaps}

    def synthesizer(self, req) -> dict:
        inp = read_inputs(req)
        if self.synth_reply is not None:
            return self.synth_reply(inp) if callable(self.synth_reply) else self.synth_reply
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


_T = {
    "en": {
        "h1": "Buyers will prefer {a} over {b}.", "h2": "Trust in the provider matters more than price.",
        "h3": "Paying in advance or committing long-term reduces sign-ups.",
        "q1": "How interested would you be in this offer? (1 = not at all, 5 = very interested)",
        "q1p": "On a scale of 1 to 5, how appealing is this offer to you?",
        "q2": "Which option would you pick?", "q2p": "If you had to choose one today, which would it be?",
        "none": "None of these",
        "q3": "How worried are you about the quality of this service? (1 = not at all, 5 = very worried)",
        "q3p": "How much concern do you have about whether this service will be good enough?",
        "q4": "What is your biggest hesitation about this offer?", "q4p": "What would stop you from trying this offer?",
        "probe": "Could you explain what would make you comfortable paying in advance?",
        "seg": "Urban adults who would buy this product",
    },
    "bn": {
        "h1": "ক্রেতারা {b}-এর চেয়ে {a} বেশি পছন্দ করবেন।", "h2": "দামের চেয়ে সেবাদাতার প্রতি আস্থা বেশি গুরুত্বপূর্ণ।",
        "h3": "আগাম পেমেন্ট বা দীর্ঘ মেয়াদের বাধ্যবাধকতা গ্রহণ কমায়।",
        "q1": "এই অফারটি পেলে আপনি কতটা আগ্রহী হবেন? (১ = একদম না, ৫ = খুব আগ্রহী)",
        "q1p": "১ থেকে ৫ এর মধ্যে এই অফারটি আপনার কাছে কতটা আকর্ষণীয়?",
        "q2": "আপনি কোন বিকল্পটি বেছে নেবেন?", "q2p": "আজই একটি বেছে নিতে হলে কোনটি নেবেন?",
        "none": "কোনোটাই না",
        "q3": "এই সেবার মান নিয়ে আপনি কতটা চিন্তিত? (১ = একদম না, ৫ = খুব চিন্তিত)",
        "q3p": "এই সেবা যথেষ্ট ভালো হবে কি না, তা নিয়ে আপনার উদ্বেগ কতটা?",
        "q4": "এই অফার নিয়ে আপনার সবচেয়ে বড় দ্বিধা কী?", "q4p": "কোন কারণে আপনি এই অফারটি চেষ্টা করবেন না?",
        "probe": "আগাম টাকা দিতে কী হলে আপনি স্বস্তি বোধ করবেন, একটু বুঝিয়ে বলবেন?",
        "seg": "শহুরে প্রাপ্তবয়স্ক যারা এই পণ্য কিনতে পারেন",
    },
}


def _template_plan(study: dict, lang: str) -> dict:
    t = _T["bn" if lang == "bn" else "en"]
    labels = [s["label"].split(":", 1)[-1].strip() for s in study["scenarios"]]
    a, b = labels[0], labels[1] if len(labels) > 1 else labels[0]
    m = study.get("market", {})
    facets = {k: m[k] for k in ("region", "age_min", "age_max") if k in m}
    return {
        "hypotheses": [{"id": "h1", "text": t["h1"].format(a=a, b=b)}, {"id": "h2", "text": t["h2"]},
                       {"id": "h3", "text": t["h3"]}],
        "panel_spec": {"size": 24, "min_personas": 12, "facets": facets, "query_text": t["seg"]},
        "questions": [
            {"id": "q1", "hypothesis_id": "h1", "kind": "LIKERT5", "text": t["q1"], "paraphrase": t["q1p"]},
            {"id": "q2", "hypothesis_id": "h3", "kind": "CHOICE", "text": t["q2"], "paraphrase": t["q2p"],
             "options": [*dict.fromkeys(labels), t["none"]]},
            {"id": "q3", "hypothesis_id": "h2", "kind": "LIKERT5", "text": t["q3"], "paraphrase": t["q3p"]},
            {"id": "q4", "hypothesis_id": "h2", "kind": "OPEN", "text": t["q4"], "paraphrase": t["q4p"]},
        ],
        "evidence_queries": [f"{study.get('title') or a} price Bangladesh", f"{a} vs {b} customer preference"],
        "probes": [{"id": "p1", "hypothesis_id": "h3", "text": t["probe"]}],
        "sensitivity": {"enabled": True, "variants": ["PARAPHRASE", "REORDER"]},
        "estimate": {"calls": 0, "tokens": 0},
    }


def _is_reordered(inp: dict) -> bool:
    """REORDER reverses CHOICE options; the fixture plan's q2 options start with the subscription option."""
    for q in inp["questions"]:
        if q["kind"] == "CHOICE":
            return q["options"][0] in ("কোনোটাই না", "None of these")
    return False

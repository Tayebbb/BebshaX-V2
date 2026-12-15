"""Simulated persona interview (AI-10, FR-15, 05 §4 Interviews).

One session = one persona, one probe, at most MAX_TURNS questions. Each turn is one FAST-tier call with
the identity card, the persona's survey answers and the most relevant earlier turns (memory); the
founder's question is passed as untrusted data. Every reply is SYNTHETIC and carries a drift flag.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from ...llm import Tier
from ..nodes._llm import request
from ..validation import schema
from . import drift
from .memory import Memory, Turn

MAX_TURNS = 4


class TurnLimit(Exception):
    pass


@dataclass
class InterviewSession:
    gateway: object
    llm_ctx: object
    interview_id: str
    persona: dict                      # persona card as selected for the run (fields carry provenance)
    facts: dict                        # drift.card_facts(card, responses)
    probe: str
    lang: str = "bn"
    seed: int | None = None
    memory: Memory = field(default_factory=Memory)

    @property
    def stated_so_far(self) -> dict:
        out: dict = {}
        for t in self.memory.turns:
            for f in t.stated_facts:
                out.setdefault(f["about"], f["value"])
        return out

    async def ask(self, question: str) -> dict:
        ordinal = len(self.memory.turns) + 1
        if ordinal > MAX_TURNS:
            raise TurnLimit(f"An interview has at most {MAX_TURNS} questions.")
        recalled = [{"question": t.question, "reply": t.reply} for t in self.memory.recall(question)]
        req = request("persona_interview", Tier.FAST,
                      {"persona": self.persona, "facts": self.facts, "memory": recalled, "probe": self.probe,
                       "lang": self.lang},
                      schema=schema("interview_turn"), step_key=f"interview:{self.interview_id}:{ordinal}",
                      seed=self.seed, temperature=0.7, untrusted=[{"id": "question", "text": question}],
                      max_output_tokens=600)
        out = (await self.gateway.generate(req, self.llm_ctx, max_repairs=1)).data
        findings, unverifiable = drift.check(self.facts, self.stated_so_far, out["stated_facts"])
        turn = Turn(ordinal, question, out["reply"], out["stated_facts"], findings)
        self.memory.add(turn)
        return {"interview_id": self.interview_id, "persona_id": self.persona["persona_id"], "ordinal": ordinal,
                "role": "persona", "text": out["reply"], "provenance": "SYNTHETIC", "drift_flag": bool(findings),
                "drift": findings, "unverifiable": unverifiable,
                "checked": [f["about"] for f in out["stated_facts"] if f["about"] not in unverifiable]}

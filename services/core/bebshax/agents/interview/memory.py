"""Persona interview memory (05 §6): turn history plus identity card, ranked by
score = 0.6·cos + 0.25·recency + 0.15·importance.

`cos` is a bag-of-words cosine until the Embedder port is wired for interviews; recency halves every
`half_life` turns; importance is 1.0 for turns that asserted facts about the persona and 0.5 otherwise.
"""
from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass, field

W_COS, W_RECENCY, W_IMPORTANCE = 0.6, 0.25, 0.15


def _bag(text: str) -> Counter:
    return Counter(w for w in re.findall(r"\w+", text.lower()) if len(w) > 2)


def cosine(a: str, b: str) -> float:
    x, y = _bag(a), _bag(b)
    dot = sum(x[w] * y[w] for w in x.keys() & y.keys())
    norm = math.sqrt(sum(v * v for v in x.values())) * math.sqrt(sum(v * v for v in y.values()))
    return dot / norm if norm else 0.0


@dataclass
class Turn:
    ordinal: int
    question: str
    reply: str
    stated_facts: list[dict] = field(default_factory=list)
    drift: list[dict] = field(default_factory=list)


@dataclass
class Memory:
    half_life: float = 4.0
    turns: list[Turn] = field(default_factory=list)

    def add(self, turn: Turn) -> None:
        self.turns.append(turn)

    def score(self, turn: Turn, query: str, now: int) -> float:
        recency = 0.5 ** ((now - turn.ordinal) / self.half_life)
        importance = 1.0 if turn.stated_facts else 0.5
        return W_COS * cosine(query, f"{turn.question} {turn.reply}") + W_RECENCY * recency + W_IMPORTANCE * importance

    def recall(self, query: str, k: int = 3) -> list[Turn]:
        now = len(self.turns) + 1
        ranked = sorted(self.turns, key=lambda t: (-self.score(t, query, now), t.ordinal))
        return sorted(ranked[:k], key=lambda t: t.ordinal)

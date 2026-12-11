"""Deterministic checks used by the Critic (AI-07) before, and instead of, any LLM judgement.

- Citation kinds: EVIDENCE cites CHUNKs; SYNTHETIC cites PANEL_STAT or RESPONSE.
- Number match (S7): every number in a SYNTHETIC claim must equal a value in the statistic it cites,
  and a DELTA claim must state the effect it cites. Every number in an EVIDENCE claim must appear in
  the text it cites. A changed figure is the most common fabrication, and no LLM is needed to catch it.

These are strict on purpose: a false "unsupported" only withholds a claim, a false "supported"
publishes a fabrication.
"""
from __future__ import annotations

import re
import unicodedata

from .policy import _BN_DIGITS

# A number not glued to a letter on its left (so "q3" and "h2" are not numbers), with an optional
# sign, thousands separators and decimals. "−" is the Unicode minus.
_NUM = re.compile(r"(?<![\w.])([+\-−]?)(\d{1,3}(?:,\d{3})+|\d+)(?:\.(\d+))?(?![\d])")
# "Daily Star states: ..." / "Daily Star-এর তথ্য অনুযায়ী: ..." — the title may contain numbers
# (a year, an issue), which the cited passage need not repeat.
_PREFIX = re.compile(r"^[^:\n]{1,160}?(?:states?|reports?|says|notes?|অনুযায়ী|মতে)\s*:\s*", re.I)
TOLERANCE = 0.005  # templates print two decimals
# The stats template quotes scenario labels (“A: 1,200 taka per month”). Numbers inside a label are the
# user's words, not statistics, so they are not checked.
_QUOTED_LABEL = re.compile(r"“[^”]{0,200}”")


def numbers(text: str, signed: bool = False) -> list[float]:
    t = unicodedata.normalize("NFKC", text or "").translate(_BN_DIGITS)
    out = []
    for sign, whole, frac in _NUM.findall(t):
        v = float(whole.replace(",", "") + (f".{frac}" if frac else ""))
        out.append(-v if signed and sign in ("-", "−") else v)
    return out


def claim_body(text: str) -> str:
    return _PREFIX.sub("", text, count=1)


def _close(a: float, b: float) -> bool:
    return abs(a - b) <= TOLERANCE + 1e-9


def evidence_number_problems(claim_text: str, cited_texts: list[str]) -> list[float]:
    """Numbers stated in the claim that appear in none of the cited passages."""
    have = [n for t in cited_texts for n in numbers(t)]
    return [n for n in numbers(claim_body(claim_text)) if not any(_close(n, h) for h in have)]


def _stat_numbers(stat: dict) -> tuple[list[float], list[float]]:
    """(allowed values, values the claim must state) for one PanelStat."""
    v, n = stat.get("value") or {}, stat.get("n")
    allowed = [float(n)] if isinstance(n, (int, float)) else []
    required: list[float] = []
    level = v.get("level")
    if isinstance(level, (int, float)):
        allowed += [level, round(level * 100, 3)]
    kind = stat.get("kind")
    if kind in ("CI", "DELTA"):
        for k in ("mean", "lo", "hi"):
            if isinstance(v.get(k), (int, float)):
                allowed.append(float(v[k]))
        if kind == "DELTA" and isinstance(v.get("mean"), (int, float)):
            required.append(float(v["mean"]))
    elif kind == "DIST":
        counts = {k: c for k, c in (v.get("counts") or {}).items() if isinstance(c, (int, float))}
        total = sum(counts.values()) or None
        for c in counts.values():
            allowed.append(float(c))
            if total:
                allowed += [round(100 * c / total), round(100 * c / total, 1)]
    elif kind == "DIVERSITY" and isinstance(v.get("entropy_norm"), (int, float)):
        allowed.append(float(v["entropy_norm"]))
    return allowed, required


def synthetic_number_problems(claim_text: str, stats: list[dict]) -> list[str]:
    """S7: the numbers in a SYNTHETIC claim must be exactly those of the statistics it cites."""
    allowed, required = [], []
    for s in stats:
        a, r = _stat_numbers(s)
        allowed += a
        required += r
    said = numbers(_QUOTED_LABEL.sub(" ", claim_text), signed=True)
    out = [f"{x:g} is not in the cited statistic" for x in said
           if not any(_close(x, a) for a in allowed)]
    out += [f"the claim does not state the cited effect {r:+.2f}" for r in required
            if not any(_close(x, r) for x in said)]
    return out

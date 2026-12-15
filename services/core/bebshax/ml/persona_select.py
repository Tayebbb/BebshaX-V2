"""LIVE `select_personas` (ML-02) over the bundled Nemotron persona packs.

Facet filter, then BM25 relevance to the panel's `query_text`, then maximal marginal relevance so the
panel is not twenty-four copies of the best match. Ties and the no-query case use a seeded RNG, so
the same seed and study pick the same panel.
"""
from __future__ import annotations

import gzip
import json
import math
import random
import re
from collections import Counter
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

PACK_DIR = Path(__file__).resolve().parents[1] / "data" / "persona_packs"
MMR_LAMBDA = 0.7
_TOKEN = re.compile(r"[0-9a-zঀ-৿]+")
_STOP = frozenset("a an and are as at be by for from has have in is it its of on or that the this to was who with".split())


def _tokens(text: str) -> list[str]:
    return [t for t in _TOKEN.findall(text.lower()) if t not in _STOP and len(t) > 1]


def _value(card: dict, key: str):
    entry = card["fields"].get(key)
    return entry["value"] if entry else None


def _profile(card: dict) -> str:
    parts = []
    for key in ("occupation", "region", "area", "education", "background", "goals", "first_language"):
        v = _value(card, key)
        if v:
            parts.append(str(v))
    for key in ("interests", "skills"):
        parts.extend(_value(card, key) or [])
    return " ".join(parts)


@dataclass(frozen=True)
class LivePack:
    slug: str
    manifest: dict
    cards: tuple[dict, ...]
    docs: tuple[tuple[str, ...], ...]
    df: dict[str, int]
    avg_len: float


@lru_cache(maxsize=4)
def load_pack(slug: str) -> LivePack:
    manifest = json.loads((PACK_DIR / f"{slug}.manifest.json").read_text(encoding="utf-8"))
    with gzip.open(PACK_DIR / f"{slug}.jsonl.gz", "rt", encoding="utf-8") as fh:
        cards = tuple(json.loads(line) for line in fh if line.strip())
    docs = tuple(tuple(_tokens(_profile(c))) for c in cards)
    df: Counter[str] = Counter()
    for d in docs:
        df.update(set(d))
    avg = sum(map(len, docs)) / max(len(docs), 1)
    return LivePack(slug, manifest, cards, docs, dict(df), avg)


def _matches(card: dict, facets: dict) -> bool:
    age = _value(card, "age")
    if isinstance(age, int):
        if facets.get("age_min") is not None and age < facets["age_min"]:
            return False
        if facets.get("age_max") is not None and age > facets["age_max"]:
            return False
    region = (facets.get("region") or "").strip().lower()
    if region:
        haystack = f"{_value(card, 'region') or ''} {card['region_label']}".lower()
        if region not in haystack:
            return False
    keywords = [k.strip().lower() for k in facets.get("occupation_keywords") or [] if k.strip()]
    if keywords:
        haystack = " ".join([str(_value(card, "occupation") or ""), *(_value(card, "skills") or [])]).lower()
        if not any(k in haystack for k in keywords):
            return False
    return True


def _bm25(pack: LivePack, idx: int, query: list[str], k1: float = 1.2, b: float = 0.75) -> float:
    doc = pack.docs[idx]
    if not doc or not query:
        return 0.0
    tf = Counter(doc)
    n = len(pack.cards)
    score = 0.0
    for term in set(query):
        f = tf.get(term)
        if not f:
            continue
        idf = math.log(1 + (n - pack.df.get(term, 0) + 0.5) / (pack.df.get(term, 0) + 0.5))
        score += idf * f * (k1 + 1) / (f + k1 * (1 - b + b * len(doc) / pack.avg_len))
    return score


def _jaccard(a: set[str], b: set[str]) -> float:
    return len(a & b) / len(a | b) if a and b else 0.0


def select(pack: LivePack, args: dict) -> dict:
    """Implements the select_personas tool contract (tools.schema.json select_personas_in/out)."""
    facets = args.get("facets") or {}
    rng = random.Random(int(args["seed"]))
    candidates = [i for i, c in enumerate(pack.cards) if _matches(c, facets)]
    meta = {
        "pack_id": f"{pack.slug}@{pack.manifest['version']}",
        "manifest_hash": pack.manifest["manifest_hash"],
        "candidates_after_filter": len(candidates),
        "mmr_lambda": MMR_LAMBDA,
        "dataset": pack.manifest["dataset"],
        "dataset_revision": pack.manifest["dataset_revision"],
    }
    if len(candidates) < int(args["min_personas"]):
        return {"status": "ABSTAINED", "abstain_reason": "Too few personas match the requested facets.",
                "personas": [], "selection_meta": meta}

    query = _tokens(args.get("query_text") or "")
    jitter = {i: rng.random() * 1e-6 for i in candidates}
    relevance = {i: _bm25(pack, i, query) + jitter[i] for i in candidates}
    top = max(relevance.values()) or 1.0
    relevance = {i: r / top for i, r in relevance.items()}
    # Only the best few hundred compete in MMR; the rest cannot win against them anyway.
    pool = sorted(candidates, key=lambda i: -relevance[i])[:400]
    sets = {i: set(pack.docs[i]) for i in pool}

    chosen: list[tuple[int, float]] = []
    size = min(int(args["size"]), len(pool))
    while len(chosen) < size:
        best, best_score = None, -math.inf
        for i in pool:
            if any(i == c for c, _ in chosen):
                continue
            redundancy = max((_jaccard(sets[i], sets[c]) for c, _ in chosen), default=0.0)
            s = MMR_LAMBDA * relevance[i] - (1 - MMR_LAMBDA) * redundancy
            if s > best_score:
                best, best_score = i, s
        chosen.append((best, best_score))  # type: ignore[arg-type]

    personas = [{"rank": r, "score": round(float(s), 4), "card": pack.cards[i]} for r, (i, s) in enumerate(chosen, 1)]
    return {"status": "SELECTED", "personas": personas, "selection_meta": meta}


@dataclass
class LivePersonaSelector:
    slug: str

    async def __call__(self, args: dict, scope) -> dict:
        return select(load_pack(self.slug), args)

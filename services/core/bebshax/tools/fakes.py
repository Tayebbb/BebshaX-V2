"""FAKE tool implementations for the walking skeleton and tests. Deterministic.
Real implementations replace these one by one (Pantha: ML-02, ML-04, ML-05, BE-06, BE-07).
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

from .registry import Scope, ToolRegistry

DEFAULT_CORPUS = [
    {"chunk_id": "chk_F001", "source_id": "src_F1", "source_title": "Office lunch prices (fixture)",
     "text": "A typical office lunch near Motijheel costs between 120 and 180 taka."},
    {"chunk_id": "chk_F002", "source_id": "src_F2", "source_title": "Tiffin service interviews (fixture)",
     "text": "Hygiene was the most cited complaint among tiffin customers, ahead of price."},
    {"chunk_id": "chk_F003", "source_id": "src_F2", "source_title": "Tiffin service interviews (fixture)",
     "text": "Several customers said they cancel subscriptions during holidays."},
]
OCCUPATIONS = ["Software engineer", "Bank clerk", "Teacher", "Sales executive", "Accountant", "Nurse"]


@dataclass
class FakeTools:
    data: object                      # agents.ports.DataStore
    persona_count: int = 24
    corpus: list[dict] = field(default_factory=lambda: list(DEFAULT_CORPUS))
    region_label: str = "Regional proxy — Bengali-speaking India, not Bangladesh"

    pack_id: str = "bn_in_proxy@fake"
    first_language: str = "Bengali"

    def registry(self) -> ToolRegistry:
        return ToolRegistry(impls={
            "search_evidence": self.search_evidence, "select_personas": self.select_personas,
            "compute_stats": self.compute_stats, "compute_robustness": self.compute_robustness,
            "resolve_citation": self.resolve_citation,
        })

    async def search_evidence(self, args: dict, scope: Scope) -> dict:
        words = {w for w in args["query"].lower().split() if len(w) > 3}
        scored = [(sum(w in c["text"].lower() for w in words), c) for c in self.corpus]
        hits = [c for s, c in sorted(scored, key=lambda x: -x[0]) if s > 0] or list(self.corpus)
        return {"hits": [{**c, "char_start": 0, "char_end": len(c["text"]), "score": 1.0 / (i + 1)}
                         for i, c in enumerate(hits[: args.get("k", 8)])]}

    async def select_personas(self, args: dict, scope: Scope) -> dict:
        meta = {"pack_id": self.pack_id, "manifest_hash": "sha256:fake", "candidates_after_filter": self.persona_count}
        if self.persona_count < args["min_personas"]:
            return {"status": "ABSTAINED", "abstain_reason": "Too few personas match the requested facets.",
                    "personas": [], "selection_meta": meta}
        n = min(args["size"], self.persona_count)
        lo = args["facets"].get("age_min", 22)
        personas = [{"rank": i + 1, "score": round(1 - i / 100, 3), "card": {
            "persona_id": f"per_F{i:03d}", "pack_id": self.pack_id, "region_label": self.region_label,
            "fields": {"age": {"value": lo + (i * 7) % 20, "provenance": "SYNTHETIC"},
                       "occupation": {"value": OCCUPATIONS[i % len(OCCUPATIONS)], "provenance": "SYNTHETIC"},
                       "first_language": {"value": self.first_language, "provenance": "SYNTHETIC"}}}} for i in range(n)]
        return {"status": "SELECTED", "personas": personas, "selection_meta": meta}

    async def compute_stats(self, args: dict, scope: Scope) -> dict:
        variant = args.get("variant", "BASE")
        rows = await self.data.responses(scope.run_id, variant)
        valid = [r for r in rows if r["valid"]]
        scenarios = sorted({r["scenario_id"] for r in rows})
        likert_qs = sorted({a["question_id"] for r in valid for a in r["answers"] if "likert" in a})
        stats = []
        for q in likert_qs:
            per = {}
            for si, s in enumerate(scenarios, start=1):
                xs = [a["likert"] for r in valid if r["scenario_id"] == s for a in r["answers"]
                      if a["question_id"] == q and "likert" in a]
                if not xs:
                    continue
                m, half = _mean_ci(xs)
                per[s] = (m, xs)
                stats.append({"stat_id": f"st_{q}S{si}{variant[0]}", "question_id": q, "scenario_id": s,
                              "variant": variant, "kind": "CI", "n": len(xs),
                              "value": {"mean": round(m, 3), "lo": round(m - half, 3), "hi": round(m + half, 3), "level": 0.95}})
            if len(per) >= 2:
                (a, (ma, xa)), (b, (mb, xb)) = list(per.items())[:2]
                d = mb - ma
                half = 1.96 * math.sqrt(_var(xa) / len(xa) + _var(xb) / len(xb))
                stats.append({"stat_id": f"st_{q}D{variant[0]}", "question_id": q, "scenario_id": None, "variant": variant,
                              "kind": "DELTA", "n": min(len(xa), len(xb)),
                              "value": {"a": a, "b": b, "mean": round(d, 3), "lo": round(d - half, 3),
                                        "hi": round(d + half, 3), "level": 0.95}})
        await self.data.save_stats(scope.run_id, stats)
        return {"seed": args["seed"], "n_valid": len(valid), "n_invalid": len(rows) - len(valid), "stats": stats}

    async def compute_robustness(self, args: dict, scope: Scope) -> dict:
        all_stats = await self.data.stats(scope.run_id)
        deltas = {(s["question_id"], s["variant"]): s for s in all_stats if s["kind"] == "DELTA"}
        verdicts = []
        for (q, v), base in sorted(deltas.items()):
            if v != "BASE":
                continue
            sign = math.copysign(1, base["value"]["mean"])
            checked = [x for x in args["variants"] if (q, x) in deltas]
            flipped = [x for x in checked if math.copysign(1, deltas[(q, x)]["value"]["mean"]) != sign]
            excludes_zero = base["value"]["lo"] > 0 or base["value"]["hi"] < 0
            verdict = "FRAGILE" if flipped else ("STABLE" if excludes_zero else "INCONCLUSIVE")
            verdicts.append({"question_id": q, "verdict": verdict, "base_delta_stat_id": base["stat_id"],
                             "variants_checked": checked, "flipped_in": flipped})
        return {"verdicts": verdicts}

    async def resolve_citation(self, args: dict, scope: Scope) -> dict:
        if args["target_kind"] == "CHUNK":
            c = next((c for c in self.corpus if c["chunk_id"] == args["target_id"]), None)
            if c is None:
                return {"resolved": False, "reason": "NOT_FOUND"}
            if args.get("quote") and args["quote"].lower() not in c["text"].lower():
                return {"resolved": False, "reason": "QUOTE_MISMATCH"}
            return {"resolved": True, "text": c["text"], "char_start": 0, "char_end": len(c["text"])}
        if args["target_kind"] == "PANEL_STAT":
            s = next((s for s in await self.data.stats(scope.run_id) if s["stat_id"] == args["target_id"]), None)
            return {"resolved": True, "stat": s} if s else {"resolved": False, "reason": "NOT_FOUND"}
        rows = await self.data.responses(scope.run_id)
        ok = any(f"{r['persona_id']}:{r['scenario_id']}:{r['variant']}" == args["target_id"] for r in rows)
        return {"resolved": True} if ok else {"resolved": False, "reason": "NOT_FOUND"}


def _var(xs: list[float]) -> float:
    if len(xs) < 2:
        return 0.0
    m = sum(xs) / len(xs)
    return sum((x - m) ** 2 for x in xs) / (len(xs) - 1)


def _mean_ci(xs: list[float]) -> tuple[float, float]:
    m = sum(xs) / len(xs)
    return m, 1.96 * math.sqrt(_var(xs) / len(xs))

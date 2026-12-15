"""Registry adapters for the real compute_stats (ML-04) and compute_robustness (ML-05) tools.

They read and write through the same DataStore port the FAKE tools use, so a worker swaps them in with
`registry.impls.update(PanelStatsTools(data).impls())`.
"""
from __future__ import annotations

from dataclasses import dataclass

from . import robustness
from .stats import Options, compute


@dataclass
class PanelStatsTools:
    data: object   # agents.ports.DataStore: responses(run_id, variant), save_stats(run_id, stats), stats(run_id)

    def impls(self) -> dict:
        return {"compute_stats": self.compute_stats, "compute_robustness": self.compute_robustness}

    async def compute_stats(self, args: dict, scope) -> dict:
        opts = Options(seed=args["seed"], variant=args.get("variant", "BASE"),
                       bootstrap_b=args.get("bootstrap_b", 2000),
                       question_ids=frozenset(args["question_ids"]) if args.get("question_ids") else None)
        rows = await self.data.responses(scope.run_id, opts.variant)
        out = compute(rows, opts)
        await self.data.save_stats(scope.run_id, out["stats"])
        return out

    async def compute_robustness(self, args: dict, scope) -> dict:
        return {"verdicts": robustness.verdicts(await self.data.stats(scope.run_id), args["variants"])}

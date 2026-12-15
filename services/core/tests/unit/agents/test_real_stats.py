"""ML-04/ML-05 integration seam: the whole FAKE workflow publishes with the real statistics and robustness tools."""
from __future__ import annotations

from bebshax.agents.runtime import Deps
from bebshax.agents.runner import ResearchRunner
from bebshax.ml.tools import PanelStatsTools

from conftest import Harness
from test_skeleton import go


class RealStatsHarness(Harness):
    def new_runner(self):
        reg = self.tools.registry()
        reg.impls.update(PanelStatsTools(self.store).impls())
        deps = Deps(run_id=self.run_id, workspace_id="ws_T", gateway=self.gateway, llm_ctx=self.ctx,
                    tools=reg, store=self.store, data=self.store, gate=self.gate)
        return ResearchRunner(deps, self.saver)


def test_workflow_publishes_on_real_stats_and_robustness():
    h = RealStatsHarness()
    assert go(h).status == "PUBLISHED"
    h.assert_stream_valid()
    stats = {s["stat_id"]: s for s in h.store._stats[h.run_id]}
    kinds = {s["kind"] for s in stats.values()}
    assert {"DIST", "DIVERSITY"} <= kinds and ("CI" in kinds or "DELTA" in kinds)
    done = [e for e in h.events if e["type"] == "node.completed" and e["payload"]["node"] == "robustness"]
    assert done, "the robustness sweep ran"

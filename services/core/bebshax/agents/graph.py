"""The research StateGraph (05 §2).

guard -> planner -> await_approval (interrupt)
      -> [evidence_analyst -> evidence_done]  and  [select_panel -> Send respond x N -> panel_done]
      -> stats (waits for both branches)
      -> robustness_start -> Send respond x variants -> robustness_done   (optional, budget-gated)
      -> critic -> replan (at most once) -> evidence_analyst -> critic
      -> synthesizer -> publish -> END
A DAG plus one bounded back-edge, so the run always terminates.
"""
from __future__ import annotations

from langgraph.graph import END, START, StateGraph

from .nodes.critic import after_critic, critic, replan
from .nodes.evidence import evidence_analyst, evidence_done
from .nodes.guard import guard
from .nodes.panel import dispatch_base, panel_done, respond, select_panel
from .nodes.planner import await_approval, planner
from .nodes.stats import after_stats, dispatch_sweep, robustness_done, robustness_start, stats
from .nodes.synthesize import publish, synthesizer
from .runtime import Deps
from .state import ResearchState


def build() -> StateGraph:
    g = StateGraph(ResearchState, context_schema=Deps)
    for name, fn in [
        ("guard", guard), ("planner", planner), ("await_approval", await_approval),
        ("evidence_analyst", evidence_analyst), ("evidence_done", evidence_done),
        ("select_panel", select_panel), ("respond", respond), ("panel_done", panel_done),
        ("stats", stats), ("robustness_start", robustness_start), ("robustness_done", robustness_done),
        ("critic", critic), ("replan", replan), ("synthesizer", synthesizer), ("publish", publish),
    ]:
        g.add_node(name, fn, destinations=_DESTINATIONS.get(name, ()))
    g.add_edge(START, "guard")
    g.add_edge("guard", "planner")
    g.add_edge("planner", "await_approval")
    g.add_edge("await_approval", "evidence_analyst")
    g.add_edge("await_approval", "select_panel")
    g.add_conditional_edges("select_panel", dispatch_base, ["respond", "panel_done"])
    g.add_edge(["evidence_done", "panel_done"], "stats")
    g.add_conditional_edges("stats", after_stats, ["robustness_start", "critic"])
    g.add_conditional_edges("robustness_start", dispatch_sweep, ["respond", "robustness_done", "critic"])
    g.add_edge("robustness_done", "critic")
    g.add_conditional_edges("critic", after_critic, ["replan", "synthesizer"])
    g.add_edge("replan", "evidence_analyst")
    g.add_edge("synthesizer", "publish")
    g.add_edge("publish", END)
    return g


# Nodes that route with Command(goto=...) declare where they may go (for graph drawing/validation).
_DESTINATIONS = {
    "evidence_analyst": ("evidence_done", "critic"),
    "respond": ("panel_done", "robustness_done"),
}

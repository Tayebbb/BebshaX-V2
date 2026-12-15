"""AX-BE-02 graph model rules (no database): published only, evidence-only SUPPORTED_BY, workspace-free ids."""
from __future__ import annotations

import pytest

from bebshax.graph.model import NotPublished, run_graph, source_graph

REC = {"workspace_id": "ws_A", "study_id": "std_1", "run_id": "run_1", "mode": "FAKE", "status": "PUBLISHED",
       "scenarios": [{"id": "scn_A", "label": "A"}, {"id": "scn_B", "label": "B"}],
       "responses": [{"persona_id": "per_1", "scenario_id": "scn_A", "variant": "BASE", "valid": True, "answers": []}],
       "claims": [
           {"id": "clm_1", "type": "EVIDENCE", "support": "SUPPORTED",
            "citations": [{"target_kind": "CHUNK", "target_id": "chk_1"}]},
           {"id": "clm_2", "type": "SYNTHETIC", "support": "SUPPORTED",
            "citations": [{"target_kind": "CHUNK", "target_id": "chk_1"},
                          {"target_kind": "RESPONSE", "target_id": "per_1:scn_A:BASE"}]},
           {"id": "clm_3", "type": "EVIDENCE", "support": "UNSUPPORTED",
            "citations": [{"target_kind": "CHUNK", "target_id": "chk_2"}]}]}


def edges(kind, es):
    return sorted((e["from"][1], e["to"][1]) for e in es if e["type"] == kind)


def test_only_published_runs_are_projected():
    with pytest.raises(NotPublished):
        run_graph({**REC, "status": "VERIFYING"})


def test_withheld_claims_are_absent_and_synthetic_claims_never_count_as_evidence():
    nodes, es = run_graph(REC)
    assert {n["id"] for n in nodes if n["label"] == "Claim"} == {"clm_1", "clm_2"}
    assert edges("SUPPORTED_BY", es) == [("clm_1", "chk_1")]
    assert ("clm_2", "run_1:per_1:scn_A:BASE") in edges("DERIVED_FROM", es)
    assert all(n["props"].get("synthetic") for n in nodes if n["label"] in ("Persona", "Response", "Segment"))


def test_sources_project_chunks_that_belong_to_them():
    nodes, es = source_graph([{"source_id": "src_1", "chunks": [{"chunk_id": "chk_1"}, {"chunk_id": "chk_2"}]}])
    assert [n["label"] for n in nodes] == ["Source", "Chunk", "Chunk"]
    assert edges("BELONGS_TO", es) == [("chk_1", "src_1"), ("chk_2", "src_1")]

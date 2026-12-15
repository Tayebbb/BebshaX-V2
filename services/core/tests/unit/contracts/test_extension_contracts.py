"""AX-BE-01 / AX-AI-01: extension contracts are additive and validate the shapes the code emits."""
from __future__ import annotations

import json
from pathlib import Path

import yaml
from jsonschema import Draft202012Validator

ROOT = Path(__file__).resolve().parents[5]
EVENTS = Draft202012Validator(json.loads((ROOT / "contracts" / "events.schema.json").read_text(encoding="utf-8")))
TOOLS = json.loads((ROOT / "contracts" / "agent" / "tools.schema.json").read_text(encoding="utf-8"))


def tool(name: str) -> Draft202012Validator:
    return Draft202012Validator({**TOOLS["$defs"][name], "$defs": TOOLS["$defs"]})


def event(payload: dict, node=None) -> dict:
    return {"schema_version": 1, "id": "run_X1:9", "run_id": "run_X1", "seq": 9, "ts": "2026-12-14T10:00:00Z", "mode": "FAKE",
            "type": "projection.status", "node": node, "payload": payload}


def test_projection_status_event_is_valid_and_strict():
    assert not list(EVENTS.iter_errors(event({"target": "GRAPH", "state": "DONE", "source_version": 2, "error_code": None})))
    assert list(EVENTS.iter_errors(event({"target": "GRAPH", "state": "MAYBE", "source_version": 2})))
    assert list(EVENTS.iter_errors(event({"target": "LAKEHOUSE", "state": "DONE", "source_version": 1}, node="stats")))


def test_search_output_accepts_retrieval_provenance_and_stays_backward_compatible():
    hit = {"chunk_id": "chk_A1", "source_id": "src_A", "text": "t", "char_start": 0, "char_end": 1, "score": 0.5}
    v = tool("search_evidence_out")
    assert not list(v.iter_errors({"hits": [hit]}))                                     # baseline unchanged
    assert not list(v.iter_errors({"hits": [{**hit, "method": "FUSED", "via": ["BELONGS_TO"]}],
                                   "retrieval": {"graph": "USED", "search_hits": 8, "graph_candidates": 3}}))
    assert list(v.iter_errors({"hits": [hit], "retrieval": {"graph": "USED", "graph_candidates": 31}}))


def test_extension_reads_are_bounded():
    v = tool("get_genome_neighbors_in")
    assert not list(v.iter_errors({"run_id": "run_X1", "hops": 2}))
    assert list(v.iter_errors({"run_id": "run_X1", "hops": 3}))
    assert list(v.iter_errors({"run_id": "run_X1", "cypher": "MATCH (n) RETURN n"}))


def test_openapi_extension_paths_exist_and_old_paths_are_untouched():
    spec = yaml.safe_load((ROOT / "contracts" / "openapi.yaml").read_text(encoding="utf-8"))
    for path in ("/v1/runs/{id}/genome", "/v1/runs/{id}/snapshot", "/v1/studies/{id}/history", "/v1/studies/{id}/compare"):
        op = spec["paths"][path]["get"]
        assert op["tags"] == ["Insights"] and "404" in op["responses"]
    assert {"/v1/runs/{id}/panel/stats", "/v1/runs/{id}/brief"} <= set(spec["paths"])
    assert spec["components"]["schemas"]["GenomeGraph"]["properties"]["nodes"]["maxItems"] == 30

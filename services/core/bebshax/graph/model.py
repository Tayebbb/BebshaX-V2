"""Customer Genome graph model (AX-BE-02, 10 §3.2): canonical records → workspace-scoped nodes and edges.

Pure functions, no database. Rules kept here so they are unit-testable:
- Only a PUBLISHED run is projected, and only its published claims (withheld claims never appear).
- A SUPPORTED_BY edge goes from an EVIDENCE claim to a CHUNK it cites, and only when the claim's
  verification support is SUPPORTED or PARTIAL. A synthetic response is never an evidence source:
  SYNTHETIC claims link to the run's responses with DERIVED_FROM, never with SUPPORTED_BY.
- Every node and edge carries workspace_id; node identity is (label, workspace_id, id).
"""
from __future__ import annotations

LABELS = ("Study", "Run", "Scenario", "Segment", "Persona", "Response", "Hypothesis", "Claim",
          "Source", "Chunk", "ValidationTest")
EDGES = ("HAS_RUN", "COMPARES", "BELONGS_TO", "PROVIDED", "UNDER_SCENARIO", "EXPRESSES_HYPOTHESIS",
         "DERIVED_FROM", "SUPPORTED_BY", "CONTRADICTS", "REQUIRES_VALIDATION")
RUN_SCOPED = ("Scenario", "Segment", "Persona", "Response", "Hypothesis", "Claim", "ValidationTest")
PUBLISHED_SUPPORT = ("SUPPORTED", "PARTIAL")


class NotPublished(Exception):
    pass


def _n(label: str, id_: str, **props) -> dict:
    return {"label": label, "id": id_, "props": props}


def _e(kind: str, a: tuple[str, str], b: tuple[str, str]) -> dict:
    return {"type": kind, "from": a, "to": b}


def source_graph(sources: list[dict]) -> tuple[list[dict], list[dict]]:
    """Ingestion-time projection (10 §3.3 step 1): Source and Chunk nodes, Chunk BELONGS_TO Source."""
    nodes, edges = [], []
    for s in sources:
        nodes.append(_n("Source", s["source_id"], title=s.get("title"), method=s.get("method")))
        for c in s.get("chunks", []):
            nodes.append(_n("Chunk", c["chunk_id"], content_hash=c.get("content_hash"),
                            char_start=c.get("char_start"), char_end=c.get("char_end")))
            edges.append(_e("BELONGS_TO", ("Chunk", c["chunk_id"]), ("Source", s["source_id"])))
    return nodes, edges


def run_graph(rec: dict) -> tuple[list[dict], list[dict]]:
    """Published run → nodes and edges. `rec` is the canonical run record (see lakehouse.store.rows_for)."""
    if rec.get("status") != "PUBLISHED":
        raise NotPublished(rec["run_id"])
    run, study = ("Run", rec["run_id"]), ("Study", rec["study_id"])
    rid = rec["run_id"]
    nodes = [_n("Study", rec["study_id"]), _n("Run", rid, mode=rec["mode"], seed=rec.get("seed"))]
    edges = [_e("HAS_RUN", study, run)]
    for s in rec.get("scenarios", []):
        nodes.append(_n("Scenario", f"{rid}:{s['id']}", label_text=s.get("label")))
        edges.append(_e("COMPARES", run, ("Scenario", f"{rid}:{s['id']}")))
    segment = ("Segment", f"{rid}:panel")
    nodes.append(_n(segment[0], segment[1], persona_pack=rec.get("persona_pack"), synthetic=True,
                    region_label=rec.get("region_label")))
    seen_personas = set()
    for r in rec.get("responses", []):
        pid = f"{rid}:{r['persona_id']}"
        if pid not in seen_personas:
            seen_personas.add(pid)
            nodes.append(_n("Persona", pid, persona_id=r["persona_id"], synthetic=True))
            edges.append(_e("BELONGS_TO", ("Persona", pid), segment))
        resp = ("Response", f"{rid}:{r['persona_id']}:{r['scenario_id']}:{r['variant']}")
        nodes.append(_n(*resp, variant=r["variant"], valid=bool(r["valid"]), synthetic=True))
        edges += [_e("PROVIDED", ("Persona", pid), resp), _e("UNDER_SCENARIO", resp, ("Scenario", f"{rid}:{r['scenario_id']}"))]
    for h in rec.get("hypotheses", []):
        nodes.append(_n("Hypothesis", f"{rid}:{h['id']}", text=h.get("text"), status="UNVALIDATED"))
    for c in rec.get("claims", []):
        if c.get("support") not in PUBLISHED_SUPPORT:
            continue   # withheld from the brief, so never shown in the explorer
        claim = ("Claim", c.get("claim_id") or c["id"])
        nodes.append(_n(*claim, type=c.get("type"), support=c.get("support"), published=True))
        edges.append(_e("DERIVED_FROM", claim, run))
        for cit in c.get("citations", []):
            if cit["target_kind"] == "CHUNK" and c.get("type") == "EVIDENCE":
                edges.append(_e("SUPPORTED_BY", claim, ("Chunk", cit["target_id"])))
            elif cit["target_kind"] == "RESPONSE":
                edges.append(_e("DERIVED_FROM", claim, ("Response", f"{rid}:{cit['target_id']}")))
        for t in c.get("validation_tests", []):
            test = ("ValidationTest", f"{claim[1]}:{t['id']}")
            nodes.append(_n(*test, method=t.get("method"), text=t.get("text")))
            edges.append(_e("REQUIRES_VALIDATION", claim, test))
    return nodes, edges

"""Validate contracts/fixtures against the C-02 schemas.

Usage:  python contracts/validate.py        (needs: pip install "jsonschema>=4.18")
Exit 0 when every fixture passes. INF-03 can call this from CI.

Two layers:
1. JSON Schema (draft 2020-12) for every fixture.
2. Semantic rules JSON Schema cannot express (listed in contracts/README.md).
   Fixtures named *.invalid_*.json must pass the schema but FAIL a semantic rule.
"""
from __future__ import annotations

import json
import sys
from datetime import datetime
from pathlib import Path

from jsonschema import Draft202012Validator

HERE = Path(__file__).resolve().parent
FIX = HERE / "fixtures"
KNOWN_EVENT_TYPES = {
    "run.status_changed", "plan.ready", "node.started", "node.completed", "node.failed",
    "tool.called", "tool.completed", "panel.progress", "evidence.claims_extracted",
    "stats.ready", "robustness.ready", "robustness.skipped", "critic.summary", "replan.started",
    "budget.updated", "model.degraded", "brief.published", "run.completed", "run.failed", "run.cancelled",
    "projection.status",
}
TERMINAL = {"PUBLISHED", "CANCELLED", "BUDGET_EXCEEDED", "FAILED_POLICY", "FAILED_VALIDATION",
            "FAILED_LLM_OUTPUT", "FAILED_PROVIDER", "FAILED_INSUFFICIENT_DATA", "FAILED_INTERNAL"}

errors: list[str] = []


def load(path: Path):
    raw = path.read_bytes()
    if raw.startswith(b"\xef\xbb\xbf"):
        errors.append(f"{path.name}: has a UTF-8 BOM; save without BOM")
    return json.loads(raw.decode("utf-8-sig"))


def validator(rel: str, ref: str | None = None) -> Draft202012Validator:
    schema = load(HERE / rel)
    if ref:
        schema = {"$schema": schema["$schema"], "$defs": schema["$defs"], "$ref": f"#/$defs/{ref}"}
    Draft202012Validator.check_schema(schema)
    return Draft202012Validator(schema)


def schema_check(v: Draft202012Validator, obj, where: str) -> bool:
    errs = sorted(v.iter_errors(obj), key=lambda e: list(e.absolute_path))
    for e in errs[:5]:
        errors.append(f"{where}: {'/'.join(map(str, e.absolute_path)) or '<root>'}: {e.message[:160]}")
    return not errs


# ---------- semantic rules ----------

def plan_rules(plan) -> list[str]:
    out = []
    qids = [q["id"] for q in plan["questions"]]
    hids = {h["id"] for h in plan["hypotheses"]}
    if len(qids) != len(set(qids)):
        out.append("duplicate question ids")
    if len(hids) != len(plan["hypotheses"]):
        out.append("duplicate hypothesis ids")
    for q in plan["questions"]:
        has_opts = "options" in q
        if (q["kind"] == "CHOICE") != has_opts:
            out.append(f"{q['id']}: options must be present exactly when kind is CHOICE")
        if has_opts and len({o.strip().lower() for o in q["options"]}) != len(q["options"]):
            out.append(f"{q['id']}: duplicate options (case-insensitive)")
        if q.get("hypothesis_id") and q["hypothesis_id"] not in hids:
            out.append(f"{q['id']}: unknown hypothesis_id {q['hypothesis_id']}")
    ps = plan["panel_spec"]
    if ps["min_personas"] > ps["size"]:
        out.append("panel_spec.min_personas > size")
    f = ps["facets"]
    if "age_min" in f and "age_max" in f and f["age_min"] > f["age_max"]:
        out.append("facets.age_min > age_max")
    if plan["sensitivity"]["enabled"] and not plan["sensitivity"]["variants"]:
        out.append("sensitivity enabled with no variants")
    return out


def policy_rules(verdict) -> list[str]:
    allow, none = verdict["decision"] == "ALLOW", verdict["category"] == "NONE"
    if allow != none:
        return ["ALLOW must carry category NONE, and REFUSE must name a BR-7 category"]
    return []


def search_step_rules(step) -> list[str]:
    n = len(step["queries"])
    if step["action"] == "SEARCH" and not 1 <= n <= 3:
        return ["SEARCH needs 1 to 3 queries"]
    if step["action"] == "FINISH" and n:
        return ["FINISH must not carry queries"]
    if len({q.strip().casefold() for q in step["queries"]}) != n:
        return ["queries repeat (case-insensitive)"]
    return []


def response_rules(resp, plan) -> list[str]:
    out = []
    qs = {q["id"]: q for q in plan["questions"]}
    seen = [a["question_id"] for a in resp["answers"]]
    if sorted(seen) != sorted(qs):
        out.append(f"answers must cover each plan question exactly once (got {seen})")
    for a in resp["answers"]:
        q = qs.get(a["question_id"])
        if not q:
            continue
        need = {"LIKERT5": "likert", "CHOICE": "choice", "OPEN": "text"}[q["kind"]]
        present = {k for k in ("likert", "choice", "text") if k in a}
        if present != {need}:
            out.append(f"{q['id']}: kind {q['kind']} needs only '{need}', got {sorted(present)}")
        if need == "choice" and "choice" in a and a["choice"] not in q.get("options", []):
            out.append(f"{q['id']}: choice not in options")
    return out


def critique_rules(crit, drafts) -> list[str]:
    out = []
    refs = {d["ref"] for d in drafts}
    seen = [c["claim_ref"] for c in crit["claims"]]
    if len(seen) != len(set(seen)):
        out.append("claim_ref repeated")
    for r in seen:
        if r not in refs:
            out.append(f"unknown claim_ref {r}")
    for c in crit["contradictions"]:
        for r in (c["claim_a_ref"], c["claim_b_ref"]):
            if r not in refs:
                out.append(f"contradiction references unknown {r}")
    return out


def draft_rules(drafts) -> list[str]:
    out = []
    refs = [d["ref"] for d in drafts]
    if len(refs) != len(set(refs)):
        out.append("duplicate draft refs")
    for d in drafts:
        if d["type"] == "EVIDENCE" and not any(c["target_kind"] == "CHUNK" for c in d["citations"]):
            out.append(f"{d['ref']}: EVIDENCE draft without a CHUNK citation (must be dropped, AI-05)")
        if d["type"] == "SYNTHETIC" and not any(c["target_kind"] in ("PANEL_STAT", "RESPONSE") for c in d["citations"]):
            out.append(f"{d['ref']}: SYNTHETIC draft must cite a panel stat or response (S7)")
    return out


def stream_rules(events) -> list[str]:
    out = []
    if not events:
        return ["empty stream"]
    run_id, mode = events[0]["run_id"], events[0]["mode"]
    prev_ts = None
    status = None
    expected = 1
    for e in events:
        if e["seq"] != expected:
            out.append(f"seq gap: expected {expected}, got {e['seq']}")
        expected = e["seq"] + 1
        if e["id"] != f"{e['run_id']}:{e['seq']}":
            out.append(f"seq {e['seq']}: id != run_id:seq")
        if e["run_id"] != run_id or e["mode"] != mode:
            out.append(f"seq {e['seq']}: run_id/mode changes mid-stream")
        if e["type"] not in KNOWN_EVENT_TYPES:
            out.append(f"seq {e['seq']}: unknown type {e['type']} in a golden fixture")
        ts = datetime.fromisoformat(e["ts"].replace("Z", "+00:00"))
        if prev_ts and ts < prev_ts:
            out.append(f"seq {e['seq']}: ts goes backwards")
        prev_ts = ts
        if e["type"] == "run.status_changed":
            if e["payload"]["from"] != status:
                out.append(f"seq {e['seq']}: from={e['payload']['from']} but current status is {status}")
            status = e["payload"]["to"]
    if status not in TERMINAL:
        out.append(f"stream ends in non-terminal status {status}")
    last = events[-1]
    if last["type"] not in ("run.completed", "run.failed", "run.cancelled"):
        out.append("last event must be run.completed / run.failed / run.cancelled")
    elif last["payload"]["status"] != status:
        out.append("terminal event status disagrees with last status change")
    return out


def semantic(where: str, problems: list[str], expect_fail: bool):
    if expect_fail and not problems:
        errors.append(f"{where}: expected a semantic failure, found none")
    if not expect_fail:
        errors.extend(f"{where}: {p}" for p in problems)


def main() -> int:
    ev = validator("events.schema.json")
    n = 0
    for path in sorted(FIX.glob("*.events.jsonl")):
        events = []
        for ln, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
            if not line.strip():
                continue
            e = json.loads(line)
            schema_check(ev, e, f"{path.name}:{ln}")
            events.append(e)
            n += 1
        semantic(path.name, stream_rules(events), False)

    agent = FIX / "agent"
    plan = load(agent / "research_plan.bn.json")
    if schema_check(validator("agent/research_plan.schema.json"), plan, "research_plan.bn.json"):
        semantic("research_plan.bn.json", plan_rules(plan), False)

    pr = validator("agent/panel_response.schema.json")
    for path in sorted(agent.glob("panel_response.*.json")):
        r = load(path)
        if schema_check(pr, r, path.name):
            semantic(path.name, response_rules(r, plan), ".invalid_" in path.name)

    drafts = load(agent / "claim_drafts.json")
    cd = validator("agent/claim_draft.schema.json")
    for i, d in enumerate(drafts):
        schema_check(cd, d, f"claim_drafts.json[{i}]")
    semantic("claim_drafts.json", draft_rules(drafts), False)

    crit = load(agent / "critique.json")
    if schema_check(validator("agent/critique.schema.json"), crit, "critique.json"):
        semantic("critique.json", critique_rules(crit, drafts), False)

    schema_check(validator("agent/brief_draft.schema.json"), load(agent / "brief_draft.bn.json"), "brief_draft.bn.json")

    es = validator("agent/evidence_search.schema.json")
    for path in sorted(agent.glob("evidence_search.*.json")):
        v = load(path)
        if schema_check(es, v, path.name):
            semantic(path.name, search_step_rules(v), ".invalid_" in path.name)

    pv = validator("agent/policy_verdict.schema.json")
    for path in sorted(agent.glob("policy_verdict.*.json")):
        v = load(path)
        if schema_check(pv, v, path.name):
            semantic(path.name, policy_rules(v), ".invalid_" in path.name)

    tools = load(FIX / "tools" / "examples.json")
    tool_names = ["search_evidence", "select_personas", "compute_stats", "compute_robustness", "resolve_citation"]
    for t in tool_names:
        if t not in tools:
            errors.append(f"tools/examples.json: missing {t}")
            continue
        for side in ("in", "out"):
            schema_check(validator("agent/tools.schema.json", f"{t}_{side}"), tools[t][side], f"tools/{t}.{side}")

    if errors:
        print(f"FAIL: {len(errors)} problem(s)")
        for e in errors:
            print("  -", e)
        return 1
    print(f"OK: {n} events in {len(list(FIX.glob('*.events.jsonl')))} streams, agent and tool fixtures valid")
    return 0


if __name__ == "__main__":
    sys.exit(main())

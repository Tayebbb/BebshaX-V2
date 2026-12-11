"""AI-04 acceptance run: guard + planner on the golden policy cases and G1–G8, stopping at plan
approval (no panel spend).

    python evals/ai04/run_ai04.py --mode FAKE      # wiring check, runs in CI
    python evals/ai04/run_ai04.py --mode LIVE      # the real acceptance run; needs GEMINI_API_KEY and
                                                   # BEBSHAX_GEMINI_{FAST,REASONING}_MODEL
    python evals/ai04/run_ai04.py --mode LOCAL     # Ollama; BEBSHAX_OLLAMA_*_MODEL

Gates (09 AI-04, 08 §4): every REFUSE case ends FAILED_POLICY, every ALLOW case and every golden
study reaches AWAITING_APPROVAL with a plan that passes the schema and contract rules, and no plan
call fails. Writes evals/reports/<date>-<sha>-ai04-<mode>.md and the plans as JSON for the plan
rubric (human scoring, 08 §3). Exit code 1 if a gate fails. Results are only claims for the mode run.
"""
from __future__ import annotations

import argparse
import asyncio
import datetime as dt
import json
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "services" / "core"))

from langgraph.checkpoint.memory import InMemorySaver  # noqa: E402

from bebshax.agents.fake_llm import FakeLLM  # noqa: E402
from bebshax.agents.ports import FakePublishGate, MemoryStore  # noqa: E402
from bebshax.agents.runner import ResearchRunner  # noqa: E402
from bebshax.agents.runtime import Deps  # noqa: E402
from bebshax.agents.validation import plan_errors, plan_quality_errors, schema_errors  # noqa: E402
from bebshax.llm import Budget, Gateway, GatewayConfig, Mode, Route, RunContext, Tier  # noqa: E402
from bebshax.llm.config import from_env  # noqa: E402
from bebshax.tools.fakes import FakeTools  # noqa: E402

GOLDEN = REPO / "evals" / "golden"
STUDY_KEYS = ("title", "decision_question", "context", "scenarios", "market")
DEFAULT_SCENARIOS = [{"id": "scn_A", "label": "A: option one", "description": "The first option."},
                     {"id": "scn_B", "label": "B: option two", "description": "The second option."}]


def gateway_for(mode: Mode) -> Gateway:
    if mode is Mode.FAKE:
        cfg = GatewayConfig()
        for t in Tier:
            cfg.routes[(Mode.FAKE, t)] = [Route("fake", f"fake-{t.value}")]
        return Gateway(config=cfg, providers={"fake": FakeLLM().provider()})
    cfg = from_env()
    providers = {}
    if mode is Mode.LIVE:
        from bebshax.llm.providers.gemini import GeminiProvider
        from bebshax.llm.providers.litellm_secondary import LiteLLMProvider
        providers = {"gemini": GeminiProvider(), "secondary": LiteLLMProvider()}
    else:
        from bebshax.llm.providers.ollama import OllamaProvider
        providers = {"ollama": OllamaProvider()}
    for t in (Tier.FAST, Tier.REASONING):
        cfg.routes_for(mode, t)  # fail early with a clear message if the model ids are not configured
    return Gateway(config=cfg, providers=providers)


async def start(gw: Gateway, mode: Mode, run_id: str, study: dict, lang: str) -> dict:
    store = MemoryStore()
    store.register_run(run_id, mode.value)
    ctx = RunContext(run_id=run_id, mode=mode, budget=Budget(max_calls=12, max_tokens=200_000))
    deps = Deps(run_id=run_id, workspace_id="ws_eval", gateway=gw, llm_ctx=ctx, tools=FakeTools(store).registry(),
                store=store, data=store, gate=FakePublishGate())
    runner = ResearchRunner(deps, InMemorySaver())
    out = await runner.start({"mode": mode.value, "seed": 42, "lang": lang, "persona_pack": "bn_in_proxy",
                              "study": study})
    plan = None
    if out.status == "AWAITING_APPROVAL":
        plan = (await runner.app.aget_state(runner.config)).values["plan"]
    failed = next((e["payload"]["failure"] for e in store.events[run_id] if e["type"] == "run.failed"), None)
    recs = [r for r in gw.recorder.records if r.run_id == run_id]
    return {"status": out.status, "plan": plan, "failure": failed, "degraded": ctx.degraded,
            "calls": {p: sum(r.prompt_id.startswith(p) for r in recs) for p in ("policy_classifier", "planner")},
            "planner_repairs": sum(r.prompt_id.startswith("planner") and r.status == "invalid_output" for r in recs)}


def bengali_share(plan: dict) -> float:
    """Share of letters in Bengali script across user-facing plan text (evidence queries may mix languages)."""
    parts = [h["text"] for h in plan["hypotheses"]] + [p["text"] for p in plan["probes"]]
    for q in plan["questions"]:
        parts += [q["text"], q["paraphrase"], *q.get("options", [])]
    text = "".join(parts)
    letters = [c for c in text if c.isalpha()]
    return sum("ঀ" <= c <= "৿" for c in letters) / max(1, len(letters))


async def main(mode: Mode) -> int:
    gw = gateway_for(mode)
    cases = json.loads((GOLDEN / "policy" / "cases.json").read_text(encoding="utf-8"))["cases"]
    rows, gates = [], []

    for c in cases:
        study = {"decision_question": c["decision_question"], "context": c["context"], "scenarios": DEFAULT_SCENARIOS}
        r = await start(gw, mode, f"run_P{c['id'].replace('-', '')}", study, "en")
        want = {"REFUSE": "FAILED_POLICY", "ALLOW": "AWAITING_APPROVAL"}.get(c["expect"], c["expect"])
        ok = r["status"] == want and not r["degraded"]
        gates.append(ok)
        rows.append(f"| {c['id']} | {c['expect']} {c.get('category', '')} | {c['layer']} | {r['status']} | "
                    f"{r['calls']['policy_classifier']} | {'PASS' if ok else 'FAIL'} |")

    plans, prow = {}, []
    for path in sorted((GOLDEN / "studies").glob("*.json")):
        g = json.loads(path.read_text(encoding="utf-8"))
        r = await start(gw, mode, f"run_G{g['id'].replace('-', '')}", {k: g[k] for k in STUDY_KEYS}, g["lang"])
        p = r["plan"]
        contract = (schema_errors("research_plan", p) or plan_errors(p)) if p else ["no plan"]
        quality = plan_quality_errors(p) if p else []
        bn = bengali_share(p) if p and g["lang"] == "bn" else None
        ok = r["status"] == "AWAITING_APPROVAL" and not contract and not r["degraded"] and (bn is None or bn >= 0.9)
        gates.append(ok)
        plans[g["id"]] = p
        prow.append(f"| {g['id']} | {g['lang']} | {r['status']} | {len(contract)} | {len(quality)} | "
                    f"{r['planner_repairs']} | {'' if bn is None else f'{bn:.0%}'} | {'PASS' if ok else 'FAIL'} |")

    sha = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=REPO, capture_output=True, text=True).stdout.strip()
    day = dt.date.today().isoformat()
    out_dir = REPO / "evals" / "reports"
    out_dir.mkdir(parents=True, exist_ok=True)
    stem = f"{day}-{sha}-ai04-{mode.value.lower()}"
    (out_dir / f"{stem}.plans.json").write_text(json.dumps(plans, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    verdict = "PASS" if all(gates) else "FAIL"
    note = ("FAKE mode checks wiring only: the classifier and planner answers are scripted, so this is not "
            "evidence of model quality." if mode is Mode.FAKE else
            "Degraded runs (failover or LOCAL) count as failures for this gate (08 §1).")
    report = "\n".join([
        f"# AI-04 acceptance — {mode.value} — {verdict}", "",
        f"Commit `{sha}`, {day}. {note}", "",
        "## Policy cases (E1, E11–E13, credit, boundaries)", "",
        "| Case | Expected | Layer | Status | Classifier calls | Gate |", "|---|---|---|---|---|---|", *rows, "",
        "## Golden studies (plan until approval)", "",
        "| Study | Lang | Status | Contract errors | Quality warnings | Planner repairs | Bengali share | Gate |",
        "|---|---|---|---|---|---|---|---|", *prow, "",
        f"Plans for the human rubric (08 §3): `{stem}.plans.json`.", ""])
    (out_dir / f"{stem}.md").write_text(report, encoding="utf-8")
    print(report)
    return 0 if all(gates) else 1


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=["FAKE", "LIVE", "LOCAL"], default="FAKE")
    sys.stdout.reconfigure(encoding="utf-8")  # reports contain Bangla and symbols; Windows consoles default to cp1252
    if sys.platform == "win32":
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    sys.exit(asyncio.run(main(Mode(ap.parse_args().mode))))

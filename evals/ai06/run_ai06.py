"""Exercise the real panel subgraph with the fixture selector and configured fast route."""
from __future__ import annotations

import argparse
import asyncio
from collections import Counter, defaultdict
from datetime import datetime
from itertools import combinations, product
import json
from pathlib import Path
from statistics import median
import subprocess
import sys
from time import perf_counter
from zoneinfo import ZoneInfo

from jsonschema import Draft202012Validator
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph

REPO = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(REPO / "evals/ai04"), str(REPO / "services/core")]
from run_ai04 import GOLDEN, gateway_for  # noqa: E402

from bebshax.agents.nodes._llm import read_inputs  # noqa: E402
from bebshax.agents.nodes.panel import dispatch_base, panel_done, questions_for, respond, select_panel  # noqa: E402
from bebshax.agents.policy import normalize, pattern  # noqa: E402
from bebshax.agents.ports import FakePublishGate, MemoryStore  # noqa: E402
from bebshax.agents.runner import MAX_CONCURRENCY  # noqa: E402
from bebshax.agents.runtime import Deps, classify_failure  # noqa: E402
from bebshax.agents.state import ResearchState  # noqa: E402
from bebshax.agents.validation import answer_errors, fidelity_errors, schema_errors  # noqa: E402
from bebshax.llm import Budget, Mode, RunContext  # noqa: E402
from bebshax.tools.fakes import FakeTools  # noqa: E402

WORDS = pattern(r"[\p{L}\p{M}\d]+")


class ProviderProbe:
    """Measure adapter calls after gateway throttling. Persist no request or reply text."""

    def __init__(self, provider):
        self.provider = provider
        self.active = self.peak = 0
        self.requests = defaultdict(list)
        self.latencies_ms = []
        self.output_failures = Counter()
        self.previous_text = {}
        self.repair_contexts_isolated = True

    async def generate(self, model, request):
        self.requests[request.step_key].append(request)
        own_text = self.previous_text.get(request.step_key)
        for message in request.messages[1:]:
            if message["role"] == "assistant":
                self.repair_contexts_isolated &= own_text is not None and message["content"] == own_text[:4000]
        self.active += 1
        self.peak = max(self.peak, self.active)
        started = perf_counter()
        try:
            result = await self.provider.generate(model, request)
            self.previous_text[request.step_key] = result.text
            try:
                data = json.loads(result.text)
            except json.JSONDecodeError:
                self.output_failures["malformed JSON"] += 1
            else:
                errors = list(Draft202012Validator(request.schema).iter_errors(data))
                if errors:
                    self.output_failures["schema: " + ", ".join(sorted({str(e.validator) for e in errors}))] += 1
                else:
                    inputs = read_inputs(request)
                    if answer_errors(data["answers"], inputs["questions"]):
                        self.output_failures["answer rules"] += 1
                    if fidelity_errors(data["answers"], inputs["persona"]):
                        self.output_failures["profile contradiction or out of role"] += 1
            return result
        finally:
            self.active -= 1
            self.latencies_ms.append(round((perf_counter() - started) * 1000))


def key_for(persona, scenario):
    return f"panel:BASE:{persona}:{scenario}"


def quality(valid, scenarios):
    answers = defaultdict(dict)
    for row in valid:
        for answer in row["answers"]:
            value = next(answer[k] for k in ("likert", "choice", "text") if k in answer)
            answers[row["scenario_id"], answer["question_id"]][row["persona_id"]] = value
    lines = []
    for question in sorted({question for _, question in answers}):
        left, right = (answers[scenario, question] for scenario in scenarios)
        paired = [(left[p], right[p]) for p in left.keys() & right.keys()]
        if paired and isinstance(paired[0][0], int):
            delta = sum(b - a for a, b in paired) / len(paired)
            sensitivity = f"mean paired B−A {delta:+.2f} Likert points"
        else:
            sensitivity = f"{sum(a != b for a, b in paired)}/{len(paired)} changed answers"
        lines.append(f"- {question}: {sensitivity}. Unique primary answers A/B: "
                     f"{len(set(left.values()))}/{len(set(right.values()))}.")
        if question not in {a["question_id"] for row in valid for a in row["answers"] if "text" in a}:
            lines.append(f"  - Distribution A: {dict(Counter(left.values()))}. B: {dict(Counter(right.values()))}.")
            continue
        for scenario, sample in zip(scenarios, (left, right), strict=True):
            texts = [normalize(value) for value in sample.values()]
            pairs = list(combinations(texts, 2))
            overlaps = []
            for a, b in pairs:
                first, second = set(WORDS.findall(a)), set(WORDS.findall(b))
                overlaps.append(len(first & second) / max(1, len(first | second)))
            lines.append(f"  - {scenario} open answers: {sum(a == b for a, b in pairs)}/{len(pairs)} exact "
                         f"and {sum(a != b and overlap >= .8 for (a, b), overlap in zip(pairs, overlaps, strict=True))}"
                         f"/{len(pairs)} nonidentical near-duplicate pairs (word Jaccard ≥0.8).")
    return lines


async def run_panel(mode):
    gw = gateway_for(mode)
    probes = {name: ProviderProbe(provider) for name, provider in gw.providers.items()}
    gw.providers.update(probes)
    study = json.loads((GOLDEN / "studies/G4-bn.json").read_text(encoding="utf-8"))
    plan = json.loads((REPO / "contracts/fixtures/agent/research_plan.bn.json").read_text(encoding="utf-8"))
    run_id = "run_AI06G4bn"
    store = MemoryStore()
    store.register_run(run_id, mode.value)
    ctx = RunContext(run_id, mode, budget=Budget(max_calls=144, max_tokens=500_000))
    deps = Deps(run_id=run_id, workspace_id="ws_eval", gateway=gw, llm_ctx=ctx,
                tools=FakeTools(store).registry(), store=store, data=store, gate=FakePublishGate())
    graph = StateGraph(ResearchState, context_schema=Deps)
    for node in (select_panel, respond, panel_done):
        graph.add_node(node)
    graph.add_edge(START, "select_panel")
    graph.add_conditional_edges("select_panel", dispatch_base, ["respond", "panel_done"])
    graph.add_edge("panel_done", END)
    app = graph.compile(checkpointer=InMemorySaver())
    config = {"configurable": {"thread_id": run_id}, "max_concurrency": MAX_CONCURRENCY}
    failure = None
    started = perf_counter()
    try:
        await app.ainvoke({"study": study, "lang": "bn", "seed": 42, "plan": plan}, config,
                          context=deps, durability="sync")
    except Exception as exc:
        failure = (*classify_failure(exc), type(exc).__name__, getattr(getattr(exc, "kind", None), "value", None))
    elapsed = perf_counter() - started
    state = (await app.aget_state(config)).values
    cards = state.get("panel", {}).get("cards", {})
    scenarios = {s["id"]: {k: s[k] for k in ("label", "description")} for s in study["scenarios"]}
    expected = {key_for(p, s): (p, s) for p, s in product(cards, scenarios)}
    questions = questions_for(plan, "BASE")
    rows = await store.responses(run_id, "BASE")
    stored = {key_for(r["persona_id"], r["scenario_id"]): r for r in rows}
    valid = [r for r in rows if r["valid"]]
    calls = gw.recorder.records
    observed = defaultdict(list)
    for probe in probes.values():
        for key, requests in probe.requests.items():
            observed[key].extend(requests)
    isolated = True
    for key, requests in observed.items():
        if key not in expected:
            isolated = False
            continue
        p, s = expected[key]
        isolated &= len(requests[0].messages) == 1
        for req in requests:
            isolated &= read_inputs(req) == {"lang": "bn", "persona": cards[p],
                                             "scenario": scenarios[s], "questions": questions}
            isolated &= req.messages[0] == requests[0].messages[0] and not req.cache
    attempts = Counter(c.step_key for c in calls if not c.cache_hit)
    reasons = {}
    for key in expected:
        row = stored.get(key)
        if row and row["valid"]:
            continue
        records = [c for c in calls if c.step_key == key]
        if row and row["answers"]:
            reasons[key] = answer_errors(row["answers"], questions) + fidelity_errors(
                row["answers"], cards[row["persona_id"]])
        elif records:
            reasons[key] = [f"{c.status} ({c.failure_kind})" for c in records]
        else:
            reasons[key] = ["no recorded provider attempt"]
    requests_by_payload = {
        key: Counter(json.dumps(r.messages, sort_keys=True) for r in requests)
        for key, requests in observed.items()
    }
    limits = {name: min(MAX_CONCURRENCY, gw.config.max_concurrent.get(name, MAX_CONCURRENCY)) for name in probes}
    gates = {
        "24 fixture cards × two scenarios and 48 provider-attempted keys": len(expected) == 48 and expected.keys() == observed.keys(),
        "48 unique stored responses, including invalids": len(rows) == 48 and expected.keys() == stored.keys(),
        "Fresh isolated context and identity association": isolated and all(p.repair_contexts_isolated for p in probes.values()),
        "No application response-cache hits": all(not c.cache_hit for c in calls),
        "Provider concurrency within configured bound": all(p.peak <= limits[n] for n, p in probes.items()),
        "Accepted rows pass schema, answer rules and deterministic fidelity checks": bool(valid) and all(
            not schema_errors("panel_response", {"answers": r["answers"]})
            and not answer_errors(r["answers"], questions)
            and not fidelity_errors(r["answers"], cards[r["persona_id"]]) for r in valid),
        "At most one repair and configured retries per request": all(
            len(payloads) <= 2 and max(payloads.values()) <= gw.config.retry.max_attempts
            for payloads in requests_by_payload.values()),
        "Budget and recorded adapter calls reconcile": len(calls) == sum(attempts.values()) == ctx.budget.used_calls
        == sum(len(p.latencies_ms) for p in probes.values()),
        "Panel finished without degrading": not failure and not ctx.degraded,
    }
    sha = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=REPO, text=True).strip()
    stamp = datetime.now(ZoneInfo("Asia/Dhaka")).date().isoformat()
    latencies = sorted(ms for p in probes.values() for ms in p.latencies_ms)
    latency = (f"{min(latencies)}/{median(latencies):g}/{latencies[(95 * len(latencies) - 1) // 100]}/"
               f"{max(latencies)} ms min/median/p95/max" if latencies else "no adapter calls")
    repaired = sum(len(payloads) - 1 for payloads in requests_by_payload.values())
    retried = sum(sum(payloads.values()) - len(payloads) for payloads in requests_by_payload.values())
    passed = all(gates.values())
    lines = [f"# AI-06 standalone {mode.value} · {'PASS' if passed else 'FAIL'}", "",
             f"Base commit `{sha}`. G4-bn with fixture cards, two scenarios, seed 42 and BASE variant.",
             "The real panel subgraph used in-memory storage and checkpointing. No planner or downstream AI calls.", "",
             "| Gate | Result |", "|---|---|",
             *(f"| {name} | {'PASS' if ok else 'FAIL'} |" for name, ok in gates.items()), "",
             f"- Attempted {len(observed)}/{len(expected)} logical keys. Stored {len(rows)}, accepted {len(valid)}, "
             f"invalid {len(rows)-len(valid)}, missing {len(expected.keys()-stored.keys())}.",
             f"- Terminal failure: {failure or 'none'}. Budget: {ctx.budget.snapshot()}.",
             f"- Adapter calls: {len(calls)}. Statuses: {dict(Counter(c.status for c in calls))}. "
             f"Failure kinds: {dict(Counter(str(c.failure_kind) for c in calls if c.failure_kind))}.",
             f"- Rejected output diagnostics: {dict(sum((p.output_failures for p in probes.values()), Counter()))}.",
             f"- Repairs: {repaired}. Gateway retries: {retried}. Adapter attempts per logical key: {dict(Counter(attempts.values()))}.",
             f"- Routes and prompts: {', '.join(sorted({f'{c.provider}/{c.model} ({c.prompt_id})' for c in calls}))}.",
             f"- Peak provider concurrency / bound: {', '.join(f'{n} {p.peak}/{limits[n]}' for n, p in probes.items() if p.peak)}.",
             f"- Tokens: {sum(c.tokens_in for c in calls):,} input, {sum(c.tokens_out for c in calls):,} output.",
             f"- Provider adapter latency: {latency}. Panel wall time: {elapsed:.2f} s.",
             f"- Valid response rate: {len(valid) / max(1, len(expected)):.1%}.", "",
             "## Invalid or missing logical responses", "",
             *([f"- {k}: {', '.join(v)}" for k, v in sorted(reasons.items())] or ["None."]), "",
             "## Synthetic diagnostics", "", *quality(valid, list(scenarios)), "",
             "Diagnostics describe simulated outputs only. Profile checks cover explicit age contradictions and "
             "out-of-role statements. Wider profile fidelity requires independent review. Provider counts are "
             "application adapter invocations and exclude any retries internal to the provider SDK. "
             "Fault behavior is exercised by the offline application regressions. ML-02 integration, the production "
             "proxy pack, provenance, and regional proxy labels remain open.", ""]
    out = REPO / "evals/reports" / f"{stamp}-{sha[:7]}-ai06-{mode.value.lower()}.md"
    out.write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(lines))
    return 0 if passed else 1


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=("FAKE", "LIVE"), required=True)
    sys.stdout.reconfigure(encoding="utf-8")
    if sys.platform == "win32":
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    sys.exit(asyncio.run(run_panel(Mode(parser.parse_args().mode))))

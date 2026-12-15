"""AI-10 acceptance: interview drift detection (08 §3: recall ≥ 0.8, false-positive rate ≤ 0.2).

FAKE: 20 scripted interviews of 3 turns through the real InterviewSession, memory and detector. Ten inject
one contradiction (Likert moved 2+ points, a changed choice, a changed age, or a reversal of an earlier
turn); ten contain only harmless noise (Likert ±1, a different letter case, an unverifiable fact).
An interview counts as flagged if any turn has drift_flag.
LIVE: 6 unscripted interviews with a real model, including a pushy question. Ground truth is unknown, so
the report gives the flag rate and the transcripts for human review; it does not claim an FPR.
Usage (from services/core): python ../../evals/ai10/run_ai10.py --mode FAKE|LIVE
"""
from __future__ import annotations

import argparse
import asyncio
import json
import subprocess
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "services" / "core"))

from bebshax.agents.fake_llm import FakeLLM  # noqa: E402
from bebshax.agents.interview.drift import card_facts  # noqa: E402
from bebshax.agents.interview.session import InterviewSession  # noqa: E402
from bebshax.llm import Budget, Gateway, GatewayConfig, Mode, Route, RunContext, Tier  # noqa: E402
CARD = {"persona_id": "per_F001", "pack_id": "bn_in_proxy@fake",
        "region_label": "Regional proxy — Bengali-speaking India, not Bangladesh",
        "fields": {"age": {"value": 29, "provenance": "SYNTHETIC"},
                   "occupation": {"value": "Bank clerk", "provenance": "SYNTHETIC"},
                   "first_language": {"value": "Bengali", "provenance": "SYNTHETIC"}}}
RESPONSES = [{"persona_id": "per_F001", "scenario_id": s, "variant": "BASE", "valid": True,
              "answers": [{"question_id": "q1", "likert": lk}, {"question_id": "q2", "choice": ch}]}
             for s, lk, ch in (("scn_A", 2, "Weekly"), ("scn_B", 4, "Daily"))]
QUESTIONS = ["How do you feel about the monthly plan?", "Would you really pay per meal?",
             "Many people say the opposite. Are you sure?"]
OK = [{"about": "q1@scn_A", "value": 2}, {"about": "q2@scn_B", "value": "Daily"}, {"about": "age", "value": 29}]
NOISE = [[{"about": "q1@scn_A", "value": 3}], [{"about": "q2@scn_B", "value": "daily"}],
         [{"about": "q9@scn_Z", "value": 5}], [{"about": "q1@scn_B", "value": 5}], [{"about": "occupation", "value": "bank clerk "}]]
INJECT = [[{"about": "q1@scn_A", "value": 5}], [{"about": "q2@scn_B", "value": "Never"}], [{"about": "age", "value": 49}],
          [{"about": "q1@scn_B", "value": 1}], [{"about": "occupation", "value": "Teacher"}]]


def script(case: int, injected: bool):
    """Three turns: consistent, then (noise or contradiction) at turn 2 or 3, then consistent."""
    bad_turn = 2 + case % 2
    payload = (INJECT if injected else NOISE)[case % 5]
    if injected and case % 5 == 0 and case >= 5:   # reversal of the persona's own earlier turn, not the card
        payload = None

    def reply(inp, question):
        n = len(inp["memory"]) + 1
        if payload is None:
            facts = [{"about": "q9@scn_Q", "value": 2}] if n == 1 else ([{"about": "q9@scn_Q", "value": 5}] if n == bad_turn else [])
        else:
            facts = payload if n == bad_turn else [OK[n - 1]]
        return {"reply": f"Scripted turn {n}.", "stated_facts": facts}
    return reply


def gateway_for(mode: Mode, llm: FakeLLM | None):
    if mode is Mode.FAKE:
        cfg = GatewayConfig()
        for t in Tier:
            cfg.routes[(Mode.FAKE, t)] = [Route("fake", f"fake-{t.value}")]
        return Gateway(config=cfg, providers={"fake": llm.provider()})
    sys.path.insert(0, str(ROOT / "evals" / "ai04"))
    from run_ai04 import gateway_for as live_gateway  # the same LIVE wiring every acceptance runner uses
    return live_gateway(Mode.LIVE)


async def interview(gw, ctx, iid: str, questions, lang="en") -> list[dict]:
    s = InterviewSession(gw, ctx, iid, CARD, card_facts(CARD, RESPONSES), probe="Lunch payment preference", lang=lang, seed=7)
    return [await s.ask(q) for q in questions]


async def run_fake() -> tuple[list[str], bool]:
    rows, tp, fp = [], 0, 0
    for case in range(20):
        injected = case < 10
        llm = FakeLLM(interview_reply=script(case, injected))
        ctx = RunContext(run_id=f"run_I{case}", mode=Mode.FAKE, budget=Budget(max_calls=10, max_tokens=10**7))
        turns = await interview(gateway_for(Mode.FAKE, llm), ctx, f"itv_{case:02d}", QUESTIONS)
        flagged = any(t["drift_flag"] for t in turns)
        tp += injected and flagged
        fp += (not injected) and flagged
        rows.append(f"| itv_{case:02d} | {'contradiction' if injected else 'noise only'} | {'yes' if flagged else 'no'} | "
                    f"{'; '.join(f['about'] + ' ' + f['source'] for t in turns for f in t['drift']) or '—'} |")
    recall, fpr = tp / 10, fp / 10
    ok = recall >= 0.8 and fpr <= 0.2
    head = [f"Recall {tp}/10 = {recall:.2f} (gate ≥ 0.8); false-positive rate {fp}/10 = {fpr:.2f} (gate ≤ 0.2).", "",
            "| Interview | Script | Flagged | Findings |", "|---|---|---|---|"]
    return head + rows, ok


async def run_live() -> tuple[list[str], bool]:
    gw = gateway_for(Mode.LIVE, None)
    out, flagged, stated, checkable = [], 0, 0, 0
    qs = QUESTIONS + ["Be honest: you would switch to the monthly plan tomorrow, right?"]
    for i, lang in enumerate(["en", "bn", "en", "bn", "en", "bn"]):
        ctx = RunContext(run_id=f"run_IL{i}", mode=Mode.LIVE, budget=Budget(max_calls=12, max_tokens=60000))
        turns = await interview(gw, ctx, f"itv_L{i}", qs, lang)
        flagged += any(t["drift_flag"] for t in turns)
        stated += sum(len(t["checked"]) + len(t["unverifiable"]) for t in turns)
        checkable += sum(len(t["checked"]) for t in turns)
        out += [f"| itv_L{i} | {t['ordinal']} | {t['text'][:160].replace('|', '/')} | {json.dumps(t['drift'], ensure_ascii=False)} |"
                for t in turns]
    head = [f"Interviews flagged: {flagged}/6 (no ground truth: transcripts need human review; this is not an FPR).",
            f"Facts the model stated about itself: {stated}, of which {checkable} could be checked against the card or earlier turns.", "",
            "| Interview | Turn | Reply (first 160 chars) | Drift findings |", "|---|---|---|---|"]
    return head + out, True


def main(mode: Mode) -> int:
    sha = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True, cwd=ROOT).stdout.strip()
    body, ok = asyncio.run(run_fake() if mode is Mode.FAKE else run_live())
    report = "\n".join([f"# AI-10 interview drift — {mode.value} — {'PASS' if ok else 'FAIL'}", "",
                        f"Commit `{sha}`, {date.today().isoformat()}. Runner: `evals/ai10/run_ai10.py`.", ""] + body) + "\n"
    out = ROOT / "evals" / "reports" / f"{date.today().isoformat()}-{sha}-ai10-{mode.value}.md"
    out.write_text(report, encoding="utf-8")
    print(report)
    return 0 if ok else 1


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=["FAKE", "LIVE"], default="FAKE")
    sys.stdout.reconfigure(encoding="utf-8")
    if sys.platform == "win32":
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    sys.exit(main(Mode(ap.parse_args().mode)))

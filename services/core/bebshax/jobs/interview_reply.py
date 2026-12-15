"""Persona replies for simulated interviews (AI-10, FR-15).

The API layer may not import agents or llm (import-linter), so it receives this responder through
``app.state.persona_responder``, wired in ``bebshax.obs.health``. The persona answers through the same
gateway as its Run: Gemini for LIVE runs, the FAKE model otherwise.
"""

from __future__ import annotations

from typing import Any

from bebshax.agents.interview import drift
from bebshax.agents.interview.memory import Turn
from bebshax.agents.interview.session import MAX_TURNS, InterviewSession, TurnLimit
from bebshax.errors import ApiError
from bebshax.llm import Budget, Mode, RunContext
from bebshax.llm.types import GatewayError

_MAX_CALLS = 3 * MAX_TURNS
_MAX_TOKENS = 60_000


def _gateway(mode: str) -> tuple[Any, Mode]:
    if mode == "LIVE":
        from bebshax.jobs.live_tools import build_live_gateway

        return build_live_gateway(), Mode.LIVE
    from bebshax.jobs.run_common import build_fake_gateway

    return build_fake_gateway(), Mode.FAKE


async def persona_reply(
    *,
    run: dict[str, Any],
    card: dict[str, Any],
    persona_id: str,
    interview_id: str,
    probe: str,
    history: list[dict[str, Any]],
    question: str,
) -> dict[str, Any]:
    """Return ``{ordinal, text, drift_flag, stated_facts}`` for the next persona turn.

    ``history`` holds earlier exchanges as ``{ordinal, question, text, stated_facts}``.
    Raises ApiError 409 past the turn limit and 503 when the model is unavailable.
    """
    if len(history) >= MAX_TURNS:
        raise ApiError(409, "INVALID_STATE", f"An interview has at most {MAX_TURNS} questions.")
    answers = [r for r in (run.get("fake_artifacts") or {}).get("responses", []) if r.get("persona_id") == persona_id]
    gateway, mode = _gateway(str(run["mode"]))
    snapshot = run.get("study_snapshot") or {}
    sim = InterviewSession(
        gateway=gateway,
        llm_ctx=RunContext(run_id=run["id"], mode=mode, budget=Budget(max_calls=_MAX_CALLS, max_tokens=_MAX_TOKENS)),
        interview_id=interview_id,
        persona=card,
        facts=drift.card_facts(card, answers),
        probe=probe,
        lang=snapshot.get("lang", "en"),
        seed=int(run["seed"]),
    )
    for t in history:
        sim.memory.add(Turn(t["ordinal"], t["question"], t["text"], t["stated_facts"] or []))
    try:
        out = await sim.ask(question)
    except TurnLimit as exc:
        raise ApiError(409, "INVALID_STATE", str(exc)) from None
    except GatewayError:
        raise ApiError(503, "UNAVAILABLE", "The persona could not answer right now. Try again shortly.") from None
    return {
        "ordinal": out["ordinal"],
        "text": out["text"],
        "drift_flag": out["drift_flag"],
        "stated_facts": sim.memory.turns[-1].stated_facts,
    }

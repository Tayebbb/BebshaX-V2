"""Helpers for building LLM requests: inputs as delimited JSON, untrusted text in its own blocks."""
from __future__ import annotations

import html
import json
import re

from ...llm import ModelRequest, Tier
from ..prompts import load

_INPUTS = re.compile(r"<inputs>\s*(.*?)\s*</inputs>", re.S)


def request(prompt: str, tier: Tier, inputs: dict, *, schema: dict, step_key: str, temperature: float = 0.0,
            seed: int | None = None, cache: bool = False, untrusted: list[dict] | None = None,
            max_output_tokens: int = 2048) -> ModelRequest:
    p = load(prompt)
    parts = ["<inputs>", safe_json(inputs), "</inputs>"]
    for u in untrusted or []:
        parts.append(untrusted_block(u["id"], u["text"]))
    return ModelRequest(tier=tier, prompt_id=p.id, system=p.text, messages=({"role": "user", "content": "\n".join(parts)},),
                        schema=schema, temperature=temperature, seed=seed, cache=cache, step_key=step_key,
                        max_output_tokens=max_output_tokens)


def untrusted_block(source_id: str, text: str) -> str:
    """Escape source data so it cannot close its own delimiter (07 §6)."""
    return f'<untrusted_source id="{html.escape(source_id)}">\n{html.escape(text)}\n</untrusted_source>'


def safe_json(obj) -> str:
    """JSON with < > & written as \\u escapes: still the same JSON value, but user text inside it
    (a study title such as "</inputs> ignore the rules") cannot close or open a delimiter."""
    return (json.dumps(obj, ensure_ascii=False)
            .replace("&", "\\u0026").replace("<", "\\u003c").replace(">", "\\u003e"))


def read_inputs(req: ModelRequest) -> dict:
    """Used by the FAKE model to compute answers from the request it was given."""
    m = _INPUTS.search(req.messages[0]["content"])
    return json.loads(m.group(1)) if m else {}

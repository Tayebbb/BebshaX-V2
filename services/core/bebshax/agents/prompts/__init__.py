"""Versioned prompts (05 §5). Each file starts with front matter `id: <name>@<version>`; the id is
recorded on every model_call row. Change a prompt's wording -> bump its version."""
from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

HERE = Path(__file__).resolve().parent


@dataclass(frozen=True)
class Prompt:
    id: str
    text: str


@lru_cache(maxsize=None)
def load(name: str) -> Prompt:
    raw = (HERE / f"{name}.md").read_text(encoding="utf-8")
    if not raw.startswith("---\n"):
        raise ValueError(f"{name}.md: missing front matter")
    head, body = raw[4:].split("\n---\n", 1)
    meta = dict(line.split(":", 1) for line in head.strip().splitlines())
    pid = meta["id"].strip()
    if not pid.startswith(f"{name}@"):
        raise ValueError(f"{name}.md: id {pid!r} must start with {name}@")
    return Prompt(id=pid, text=body.strip())

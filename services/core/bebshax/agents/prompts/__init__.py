"""Versioned prompts (05 §5). Each file has YAML front matter `id: <name>@<version>` (parsed with
python-frontmatter); the id is recorded on every model_call row. Change the wording -> bump the version."""
from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import frontmatter

HERE = Path(__file__).resolve().parent


@dataclass(frozen=True)
class Prompt:
    id: str
    text: str


@lru_cache(maxsize=None)
def load(name: str) -> Prompt:
    post = frontmatter.loads((HERE / f"{name}.md").read_text(encoding="utf-8"))
    pid = str(post.metadata.get("id", ""))
    if not pid.startswith(f"{name}@") or not pid.split("@", 1)[1].isdigit():
        raise ValueError(f"{name}.md: front matter id {pid!r} must look like {name}@<version>")
    return Prompt(id=pid, text=post.content.strip())

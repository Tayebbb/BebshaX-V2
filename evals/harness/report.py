"""Report files: evals/reports/<date>-<sha>-<name>.md (08: every number cites its commit)."""

from __future__ import annotations

import datetime as dt
import os
import subprocess
from pathlib import Path

from .core import REPO

REPORTS = REPO / "evals" / "reports"


def git_sha() -> str:
    sha = os.environ.get("GITHUB_SHA", "")[:7]
    if sha:
        return sha
    out = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=REPO, capture_output=True, text=True, check=False)
    return out.stdout.strip() or "unknown"


def git_dirty() -> bool:
    out = subprocess.run(
        ["git", "status", "--porcelain", "--untracked-files=no"], cwd=REPO, capture_output=True, text=True, check=False
    )
    return bool(out.stdout.strip())


def write_report(name: str, lines: list[str], out_dir: Path | None = None) -> Path:
    sha = git_sha()
    out = out_dir or Path(os.environ.get("EVAL_REPORT_DIR", REPORTS))
    out.mkdir(parents=True, exist_ok=True)
    path = out / f"{dt.date.today().isoformat()}-{sha}-{name}.md"
    header = [
        f"<!-- commit {sha}{' (uncommitted changes)' if git_dirty() else ''}; "
        f"generated {dt.datetime.now(dt.timezone.utc).isoformat(timespec='seconds')} -->"
    ]
    path.write_text("\n".join(header + lines) + "\n", encoding="utf-8")
    return path

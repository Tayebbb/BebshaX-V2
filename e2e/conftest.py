"""Shared setup for e2e/ (owner: Sazid). Puts the repo root and services/core on sys.path so tests
use public interfaces only: bebshax.* entry points and evals.harness."""

from __future__ import annotations

import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
for p in (REPO, REPO / "services" / "core"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

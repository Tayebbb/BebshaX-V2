"""bebshax.demo (owner: Sazid, INF-09): REPLAY engine and demo seed.

May import `domain` and `data` only; never `agents` or `llm` (04 §2, enforced by import-linter).
A REPLAY run never calls a model (BR-12) and is always labelled REPLAY.
"""

from bebshax.demo.replay import (
    REPLAY_MODE,
    JsonlEventSource,
    ListEventSink,
    Replay,
    ReplayBadge,
    ReplayError,
    ReplayService,
    build_replay,
    diff_except_mode,
    pace,
)

__all__ = [
    "REPLAY_MODE",
    "JsonlEventSource",
    "ListEventSink",
    "Replay",
    "ReplayBadge",
    "ReplayError",
    "ReplayService",
    "build_replay",
    "diff_except_mode",
    "pace",
]

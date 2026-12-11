"""Where model_call rows go. The gateway writes one CallRecord per attempt.

The Postgres implementation writes to the model_call table (schema owned by data/, Pantha);
it only needs to implement `record`. InMemoryRecorder is for tests and FAKE runs.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol

from .types import CallRecord


class CallRecorder(Protocol):
    async def record(self, rec: CallRecord) -> None: ...


@dataclass
class InMemoryRecorder:
    records: list[CallRecord] = field(default_factory=list)

    async def record(self, rec: CallRecord) -> None:
        self.records.append(rec)

"""Recorder protocol and its in-memory implementation."""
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

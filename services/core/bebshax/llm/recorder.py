"""Where model_call rows go. The gateway writes one CallRecord per attempt.

The Postgres implementation writes to the model_call table (schema owned by data/, Pantha);
it only needs to implement `record`. InMemoryRecorder is for tests and FAKE runs.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Protocol

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from .types import CallRecord


class CallRecorder(Protocol):
    async def record(self, rec: CallRecord) -> None: ...


@dataclass
class InMemoryRecorder:
    records: list[CallRecord] = field(default_factory=list)

    async def record(self, rec: CallRecord) -> None:
        self.records.append(rec)


@dataclass
class PostgresRunCallRecorder:
    """Persist a gateway call against its existing Run and Workspace."""

    sessions: async_sessionmaker[AsyncSession]
    workspace_id: str

    async def record(self, rec: CallRecord) -> None:
        from bebshax.data.models import ModelCall

        values = asdict(rec)
        values["failure_kind"] = rec.failure_kind.value if rec.failure_kind else None
        async with self.sessions.begin() as session:
            session.add(ModelCall(workspace_id=self.workspace_id, **values))

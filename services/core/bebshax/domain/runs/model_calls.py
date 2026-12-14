"""Persist gateway call metadata for a Run."""

from dataclasses import asdict, dataclass

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from bebshax.data.models import ModelCall
from bebshax.llm.types import CallRecord


@dataclass
class PostgresRunCallRecorder:
    """Persist a gateway call against its existing Run and Workspace."""

    sessions: async_sessionmaker[AsyncSession]
    workspace_id: str

    async def record(self, rec: CallRecord) -> None:
        values = asdict(rec)
        values["failure_kind"] = rec.failure_kind.value if rec.failure_kind else None
        async with self.sessions.begin() as session:
            session.add(ModelCall(workspace_id=self.workspace_id, **values))

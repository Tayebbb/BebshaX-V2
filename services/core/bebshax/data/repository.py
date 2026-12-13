"""Workspace-scoped persistence with transactions managed by the caller."""

from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import delete, func, insert, literal_column, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from .models import (
    ApiIdempotency, Brief, Citation, Claim, Contradiction, ModelCall, PanelMember,
    PanelResponse, PanelStat, Run, RunDispatch, RunEvent, RunStep, Scenario, Source, SourceChunk,
    SourceIngestionRequest, SourceStagedUpload, Study,
)
from .models.runs import ACTIVE_STATES

_TABLES = {
    model: model.__table__
    for model in (
        ApiIdempotency, Brief, Citation, Claim, Contradiction, ModelCall, PanelMember,
        PanelResponse, PanelStat, Run, RunDispatch, RunEvent, RunStep, Scenario, Source, SourceChunk,
        SourceIngestionRequest, SourceStagedUpload, Study,
    )
}


def _check_data(values):
    for value in values:
        if type(value) in (str, int, float, bool, bytes, datetime, UUID, type(None)):
            continue
        if type(value) is dict and all(type(key) is str for key in value):
            _check_data(value.values())
        elif type(value) is list:
            _check_data(value)
        else:
            raise TypeError("Repository arguments must be data values")


class WorkspaceRepository:
    """Persist scoped models and return detached row dictionaries.

    Use the model class to select the record type and pass composite primary keys
    as named arguments. Workspace ownership comes from the bound scope.
    """

    def __init__(self, session: AsyncSession, workspace_id: str):
        if type(workspace_id) is not str or not workspace_id.strip():
            raise ValueError("workspace_id is required")
        self.__session = session
        self.__workspace_id = workspace_id

    def _scope(self, table):
        return table.c.workspace_id == self.__workspace_id

    def _identity(self, table, key):
        expected = set(table.primary_key.columns.keys()) - {"workspace_id"}
        if key.keys() != expected:
            raise ValueError(f"Expected primary key fields: {', '.join(sorted(expected))}")
        _check_data(key.values())
        return [self._scope(table), *(table.c[name] == value for name, value in key.items())]

    @staticmethod
    def _check_values(table, values, *, updating: bool):
        read_only = {"workspace_id", "created_at", "updated_at"}
        read_only.update(column.key for column in table.c if column.computed is not None)
        if updating:
            read_only.update(table.primary_key.columns.keys())
            if table is Run.__table__:
                read_only.update(("study_id", "study_snapshot", "pack_id", "replayed_from_run_id"))
        else:
            read_only.update(column.key for column in table.primary_key if column.server_default is not None)
        invalid = (values.keys() - table.c.keys()) | (values.keys() & read_only)
        if invalid:
            raise ValueError(f"Cannot write fields: {', '.join(sorted(invalid))}")
        _check_data(values.values())

    async def add(self, model, /, **values: Any) -> dict[str, Any]:
        table = _TABLES[model]
        self._check_values(table, values, updating=False)
        statement = insert(table).values(**values, workspace_id=self.__workspace_id).returning(table)
        result = await self.__session.execute(statement)
        return dict(result.mappings().one())

    async def get(self, model, /, *, for_update: bool = False, **key: Any) -> dict[str, Any] | None:
        table = _TABLES[model]
        statement = select(table).where(*self._identity(table, key))
        if for_update:
            statement = statement.with_for_update()
        result = await self.__session.execute(statement)
        row = result.mappings().one_or_none()
        return None if row is None else dict(row)

    async def list(self, model, /, **filters: Any) -> list[dict[str, Any]]:
        table = _TABLES[model]
        if "workspace_id" in filters or filters.keys() - table.c.keys():
            raise ValueError("Expected record fields within the bound Workspace")
        _check_data(filters.values())
        tie_breakers = [column.desc() for column in table.primary_key if column.key != "workspace_id"]
        statement = (
            select(table)
            .where(self._scope(table), *(table.c[name] == value for name, value in filters.items()))
            .order_by(table.c.created_at.desc(), *tie_breakers)
        )
        result = await self.__session.execute(statement)
        return [dict(row) for row in result.mappings()]

    async def update(self, model, values: dict[str, Any], /, **key: Any) -> dict[str, Any] | None:
        table = _TABLES[model]
        self._check_values(table, values, updating=True)
        if not values:
            raise ValueError("At least one field is required")
        statement = update(table).where(*self._identity(table, key)).values(values).returning(table)
        result = await self.__session.execute(statement)
        row = result.mappings().one_or_none()
        return None if row is None else dict(row)

    async def delete(self, model, /, **key: Any) -> bool:
        table = _TABLES[model]
        statement = delete(table).where(*self._identity(table, key)).returning(table.c.workspace_id)
        result = await self.__session.execute(statement)
        return result.scalar_one_or_none() is not None

    async def study_run_state(self, study_id: str) -> dict[str, Any] | None:
        """Read Run-derived Study fields within the bound Workspace."""
        if type(study_id) is not str:
            raise TypeError("study_id must be a string")
        studies = _TABLES[Study]
        runs = _TABLES[Run]
        study_runs = select(runs.c.id).where(self._scope(runs), runs.c.study_id == studies.c.id)
        statement = select(
            study_runs.exists().label("has_runs"),
            study_runs.where(runs.c.status.in_(ACTIVE_STATES)).scalar_subquery().label("active_run_id"),
        ).where(self._scope(studies), studies.c.id == study_id)
        result = await self.__session.execute(statement)
        row = result.mappings().one_or_none()
        return None if row is None else dict(row)

    async def search_chunks(self, study_id: str, query: str, *, limit: int = 20) -> list[dict[str, Any]]:
        if type(study_id) is not str or type(query) is not str:
            raise TypeError("study_id and query must be strings")
        if type(limit) is not int or not 1 <= limit <= 100:
            raise ValueError("limit must be between 1 and 100")
        chunks = _TABLES[SourceChunk]
        sources = _TABLES[Source]
        terms = func.plainto_tsquery(literal_column("'simple'::regconfig"), query)
        statement = (
            select(chunks)
            .join(sources, (sources.c.id == chunks.c.source_id) &
                  (sources.c.workspace_id == chunks.c.workspace_id))
            .where(self._scope(chunks), sources.c.study_id == study_id, chunks.c.tsv.bool_op("@@")(terms))
            .order_by(func.ts_rank(chunks.c.tsv, terms).desc(), chunks.c.id.desc())
            .limit(limit)
        )
        result = await self.__session.execute(statement)
        return [dict(row) for row in result.mappings()]

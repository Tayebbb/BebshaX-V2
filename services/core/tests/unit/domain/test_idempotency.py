"""Unit tests for idempotency advisory locking and concurrent request serialization."""
from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from typing import Any
from uuid import uuid4

import pytest
from sqlalchemy.sql.elements import TextClause

from bebshax.domain.runs.idempotency import lookup_idempotency, store_idempotency


class _FakeResult:
    def __init__(self, row: dict[str, Any] | None = None) -> None:
        self._row = row

    def mappings(self) -> "_FakeResult":
        return self

    def one_or_none(self) -> dict[str, Any] | None:
        return self._row


class _RecordingPostgresSession:
    def __init__(self) -> None:
        self.bind = SimpleNamespace(dialect=SimpleNamespace(name="postgresql"))
        self.calls: list[tuple[str, Any]] = []

    async def execute(self, stmt: Any, params: dict[str, Any] | None = None) -> _FakeResult:
        if isinstance(stmt, TextClause):
            self.calls.append(("text", (str(stmt), params)))
        else:
            self.calls.append(("select", stmt))
        return _FakeResult(None)


@pytest.mark.asyncio
async def test_lookup_idempotency_acquires_pg_advisory_xact_lock_on_postgresql() -> None:
    session = _RecordingPostgresSession()
    key = uuid4()

    hit = await lookup_idempotency(
        session,  # type: ignore[arg-type]
        workspace_id="ws_1",
        key=key,
        operation="POST /v1/studies/{id}/runs",
        target_id="std_1",
        request_hash="abc123",
    )

    assert hit is None
    assert len(session.calls) == 2
    kind, payload = session.calls[0]
    assert kind == "text"
    sql_text, params = payload
    assert "pg_advisory_xact_lock(hashtextextended(:lock_key, 0))" in sql_text
    assert params == {"lock_key": f"idempotency:ws_1:{key}"}
    assert session.calls[1][0] == "select"


@pytest.mark.asyncio
async def test_concurrent_matching_requests_serialize_and_accept_once() -> None:
    advisory_locks: dict[str, asyncio.Lock] = {}
    stored_rows: dict[tuple[str, str], dict[str, Any]] = {}

    class _ConcurrentTxSession:
        def __init__(self) -> None:
            self.bind = SimpleNamespace(dialect=SimpleNamespace(name="postgresql"))
            self._held_locks: list[asyncio.Lock] = []

        async def __aenter__(self) -> "_ConcurrentTxSession":
            return self

        async def __aexit__(self, *args: Any) -> None:
            for lock in reversed(self._held_locks):
                lock.release()
            self._held_locks.clear()

        async def execute(self, stmt: Any, params: dict[str, Any] | None = None) -> _FakeResult:
            if isinstance(stmt, TextClause) and "pg_advisory_xact_lock" in str(stmt):
                assert params is not None
                lock_key = params["lock_key"]
                lock = advisory_locks.setdefault(lock_key, asyncio.Lock())
                await lock.acquire()
                self._held_locks.append(lock)
                return _FakeResult(None)

            # Insert / upsert into api_idempotency
            if hasattr(stmt, "table") and stmt.table.name == "api_idempotency":
                compiled = stmt.compile()
                p = compiled.params
                stored_rows[(p["workspace_id"], str(p["key"]))] = {
                    "workspace_id": p["workspace_id"],
                    "key": p["key"],
                    "endpoint": p["endpoint"],
                    "request_hash": p["request_hash"],
                    "response_status": p["response_status"],
                    "response_body": p["response_body"],
                    "response_etag": p["response_etag"],
                    "expires_at": datetime.now(timezone.utc) + timedelta(hours=24),
                }
                return _FakeResult(None)

            # Select from api_idempotency
            compiled = stmt.compile()
            p = compiled.params
            ws_id = p.get("workspace_id_1")
            key_val = str(p.get("key_1"))
            return _FakeResult(stored_rows.get((ws_id, key_val)))

    key = uuid4()
    accepted_count = 0

    async def _handle_request(req_idx: int) -> dict[str, Any]:
        nonlocal accepted_count
        async with _ConcurrentTxSession() as session:
            hit = await lookup_idempotency(
                session,  # type: ignore[arg-type]
                workspace_id="ws_1",
                key=key,
                operation="POST /v1/studies/{id}/runs",
                target_id="std_1",
                request_hash="same_hash",
            )
            if hit is not None:
                return hit.body
            # Yield to simulate DB work between lookup and store
            await asyncio.sleep(0.02)
            accepted_count += 1
            body = {"id": f"run_{req_idx}", "version": 1}
            await store_idempotency(
                session,  # type: ignore[arg-type]
                workspace_id="ws_1",
                key=key,
                study_id="std_1",
                operation="POST /v1/studies/{id}/runs",
                request_hash="same_hash",
                response_status=202,
                response_body=body,
                response_etag='W/"1"',
            )
            return body

    res1, res2 = await asyncio.gather(_handle_request(1), _handle_request(2))
    assert accepted_count == 1
    assert res1 == res2

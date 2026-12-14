"""Unit tests for per-user rolling-hour Run execution quota (Ticket 02)."""
from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone
from typing import Any

import pytest
from sqlalchemy.sql.dml import Delete
from sqlalchemy.sql.selectable import Select

from bebshax.domain.runs.quota import (
    USER_RUN_LIMIT,
    UserRunRateLimitExceeded,
    enforce_user_run_quota,
)


class _FakeMappings:
    def __init__(self, rows: list[dict[str, Any]]) -> None:
        self._rows = rows

    def one_or_none(self) -> dict[str, Any] | None:
        return self._rows[0] if self._rows else None

    def all(self) -> list[dict[str, Any]]:
        return list(self._rows)


class _FakeResult:
    def __init__(self, rows: list[dict[str, Any]]) -> None:
        self._rows = rows

    def mappings(self) -> _FakeMappings:
        return _FakeMappings(self._rows)

    def scalars(self) -> list[Any]:
        return [next(iter(r.values())) for r in self._rows]


class _FakeQuotaSession:
    """In-memory async session supporting User FOR UPDATE locking and Run quota queries."""

    def __init__(self) -> None:
        self.users: dict[str, dict[str, Any]] = {
            "usr_a": {"id": "usr_a"},
            "usr_b": {"id": "usr_b"},
        }
        self.workspaces: dict[str, dict[str, Any]] = {
            "ws_a1": {"id": "ws_a1", "owner_user_id": "usr_a"},
            "ws_a2": {"id": "ws_a2", "owner_user_id": "usr_a"},
            "ws_b1": {"id": "ws_b1", "owner_user_id": "usr_b"},
        }
        self.runs: list[dict[str, Any]] = []
        self.locked_user_ids: list[str] = []
        self._user_locks: dict[str, asyncio.Lock] = {
            "usr_a": asyncio.Lock(),
            "usr_b": asyncio.Lock(),
        }

    async def execute(self, stmt: Any) -> _FakeResult:
        assert isinstance(stmt, (Select, Delete))
        if isinstance(stmt, Delete):
            return _FakeResult([])
        sql = str(stmt)
        params = stmt.compile().params

        if 'FROM "user"' in sql:
            user_id = next((v for k, v in params.items() if k.startswith("id")), None)
            if "FOR UPDATE" in sql and user_id in self._user_locks:
                await self._user_locks[user_id].acquire()
                self.locked_user_ids.append(user_id)
            row = self.users.get(user_id)
            return _FakeResult([row] if row is not None else [])

        if "FROM run_admission" in sql:
            owner_id = next((v for k, v in params.items() if "user_id" in k), None)
            window_start = next((v for k, v in params.items() if "created_at" in k), None)
            owned_ws = {
                ws["id"] for ws in self.workspaces.values() if ws["owner_user_id"] == owner_id
            }
            matching = [
                {"created_at": r["created_at"]}
                for r in self.runs
                if r["workspace_id"] in owned_ws
                and r["mode"] != "REPLAY"
                and r["created_at"] > window_start
            ]
            matching.sort(key=lambda r: r["created_at"])
            return _FakeResult(matching)

        raise AssertionError(f"Unexpected SQL in _FakeQuotaSession: {sql}")

    def release_locks(self) -> None:
        for lock in self._user_locks.values():
            if lock.locked():
                lock.release()


@pytest.mark.asyncio
async def test_quota_allows_five_runs_across_workspaces_and_blocks_sixth_with_retry_after() -> None:
    session = _FakeQuotaSession()
    now = datetime(2026, 12, 13, 18, 0, 0, tzinfo=timezone.utc)
    # 5 runs across two workspaces owned by usr_a within the last hour
    session.runs = [
        {"id": "run_1", "workspace_id": "ws_a1", "mode": "FAKE", "created_at": now - timedelta(minutes=45, seconds=30)},
        {"id": "run_2", "workspace_id": "ws_a2", "mode": "LIVE", "created_at": now - timedelta(minutes=30)},
        {"id": "run_3", "workspace_id": "ws_a1", "mode": "LOCAL", "created_at": now - timedelta(minutes=20)},
        {"id": "run_4", "workspace_id": "ws_a2", "mode": "FAKE", "created_at": now - timedelta(minutes=10)},
        {"id": "run_5", "workspace_id": "ws_a1", "mode": "FAKE", "created_at": now - timedelta(minutes=1)},
    ]

    with pytest.raises(UserRunRateLimitExceeded) as exc_info:
        await enforce_user_run_quota(session, user_id="usr_a", now=now)

    session.release_locks()
    assert session.locked_user_ids == ["usr_a"]
    assert exc_info.value.limit == USER_RUN_LIMIT
    # Oldest run was 45m30s ago -> expires in 14m30s = 870 seconds
    assert exc_info.value.retry_after_s == 870


@pytest.mark.asyncio
async def test_quota_allows_after_oldest_run_expires_and_excludes_replay_and_other_users() -> None:
    session = _FakeQuotaSession()
    now = datetime(2026, 12, 13, 18, 0, 0, tzinfo=timezone.utc)
    session.runs = [
        # Expired (exactly 1h ago) -> not counted
        {"id": "run_old", "workspace_id": "ws_a1", "mode": "FAKE", "created_at": now - timedelta(hours=1)},
        # REPLAY -> not counted
        {"id": "run_replay", "workspace_id": "ws_a1", "mode": "REPLAY", "created_at": now - timedelta(minutes=5)},
        # Other user -> not counted
        {"id": "run_other", "workspace_id": "ws_b1", "mode": "FAKE", "created_at": now - timedelta(minutes=5)},
        # 4 active/recent non-REPLAY runs for usr_a
        {"id": "run_1", "workspace_id": "ws_a1", "mode": "FAKE", "created_at": now - timedelta(minutes=50)},
        {"id": "run_2", "workspace_id": "ws_a2", "mode": "FAKE", "created_at": now - timedelta(minutes=40)},
        {"id": "run_3", "workspace_id": "ws_a1", "mode": "FAKE", "created_at": now - timedelta(minutes=30)},
        {"id": "run_4", "workspace_id": "ws_a2", "mode": "FAKE", "created_at": now - timedelta(minutes=20)},
    ]

    await enforce_user_run_quota(session, user_id="usr_a", now=now)
    session.release_locks()


@pytest.mark.asyncio
async def test_quota_serializes_concurrent_admissions_via_user_lock() -> None:
    session = _FakeQuotaSession()
    now = datetime(2026, 12, 13, 18, 0, 0, tzinfo=timezone.utc)
    # 4 existing runs -> only 1 more slot available
    for idx in range(4):
        session.runs.append(
            {
                "id": f"run_{idx}",
                "workspace_id": "ws_a1",
                "mode": "FAKE",
                "created_at": now - timedelta(minutes=10 - idx),
            }
        )

    results: list[str] = []

    async def _admit(run_id: str) -> None:
        try:
            await enforce_user_run_quota(session, user_id="usr_a", now=now)
            # Yield before inserting to verify the User lock serializes both callers
            await asyncio.sleep(0.01)
            session.runs.append(
                {"id": run_id, "workspace_id": "ws_a2", "mode": "FAKE", "created_at": now}
            )
            results.append("ok")
        except UserRunRateLimitExceeded:
            results.append("rate_limited")
        finally:
            if session._user_locks["usr_a"].locked():
                session._user_locks["usr_a"].release()

    await asyncio.gather(_admit("run_c1"), _admit("run_c2"))
    assert sorted(results) == ["ok", "rate_limited"]
    assert len(session.runs) == 5

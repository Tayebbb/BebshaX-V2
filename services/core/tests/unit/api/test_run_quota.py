"""API unit tests for per-user rolling-hour Run execution quota (Ticket 02)."""
from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone
from typing import Any
from uuid import uuid4

from fastapi.testclient import TestClient
import httpx
import pytest
from sqlalchemy.sql.selectable import Select

from bebshax.api.auth.verifier import FirebaseTokenVerifier
from bebshax.api.db import get_db_session
from bebshax.obs.health import create_app
from tests.unit.api.test_runs import (
    _FakeJobQueue,
    _FakeResult,
    _InMemoryRunSession,
    _KID,
    _PROJECT_ID,
    _PUBLIC_JWK,
    _make_token,
)


class _QuotaInMemorySession(_InMemoryRunSession):
    """Extends _InMemoryRunSession with multi-workspace ownership, User FOR UPDATE, and quota queries."""

    def __init__(self) -> None:
        super().__init__()
        now = datetime.now(timezone.utc)
        # Add a second workspace owned by usr_owner to verify cross-workspace counting
        self.workspaces["ws_own_2"] = {
            "id": "ws_own_2",
            "kind": "PERSONAL",
            "owner_user_id": "usr_owner",
        }
        self.studies.append(
            {
                "id": "std_01OWN2000000000000000001",
                "workspace_id": "ws_own_2",
                "title": "Second Workspace Study",
                "decision_question": "Should we launch a second product line in Sylhet?",
                "context": "Urban households",
                "market": {"region": "Sylhet"},
                "lang": "en",
                "persona_pack": "bn_in_proxy",
                "version": 1,
                "created_at": now,
                "updated_at": now,
            }
        )
        self.user_locks: dict[str, asyncio.Lock] = {
            "usr_owner": asyncio.Lock(),
            "usr_other": asyncio.Lock(),
        }
        self.locked_user_ids: list[str] = []

    async def execute(self, stmt: Any) -> _FakeResult:
        if isinstance(stmt, Select):
            sql = str(stmt)
            params = stmt.compile().params

            if 'FROM "user"' in sql and "FOR UPDATE" in sql:
                user_id = next((v for k, v in params.items() if k.startswith("id")), None)
                if user_id in self.user_locks:
                    await self.user_locks[user_id].acquire()
                    self.locked_user_ids.append(user_id)
                row = next((u for u in self.users.values() if u["id"] == user_id), None)
                return _FakeResult([row] if row is not None else [])

            if "FROM run" in sql and "JOIN workspace" in sql and "firebase_uid" not in sql:
                owner_id = next((v for k, v in params.items() if "owner_user_id" in k), None)
                window_start = next((v for k, v in params.items() if "created_at" in k), None)
                excluded_mode = next((v for k, v in params.items() if "mode" in k), None)
                owned_ws = {
                    ws["id"] for ws in self.workspaces.values() if ws["owner_user_id"] == owner_id
                }
                rows = [
                    {"created_at": r["created_at"]}
                    for r in self.runs
                    if r["workspace_id"] in owned_ws
                    and r["mode"] != excluded_mode
                    and r["created_at"] > window_start
                ]
                rows.sort(key=lambda r: r["created_at"])
                return _FakeResult(rows)

        return await super().execute(stmt)

    def release_user_locks(self) -> None:
        for lock in self.user_locks.values():
            if lock.locked():
                lock.release()

    async def commit(self) -> None:
        await super().commit()
        self.release_user_locks()

    async def rollback(self) -> None:
        await super().rollback()
        self.release_user_locks()


def _make_quota_client(session: _QuotaInMemorySession) -> TestClient:
    app = create_app()
    app.state.token_verifier = FirebaseTokenVerifier(
        _PROJECT_ID,
        transport=httpx.MockTransport(
            lambda request: httpx.Response(200, json={"keys": [_PUBLIC_JWK]})
        ),
    )
    app.state.queue = _FakeJobQueue()

    async def _override_session():
        yield session

    app.dependency_overrides[get_db_session] = _override_session
    return TestClient(app)


def test_sixth_run_across_user_workspaces_returns_429_with_retry_after() -> None:
    session = _QuotaInMemorySession()
    client = _make_quota_client(session)
    token = _make_token("uid-owner")
    now = datetime.now(timezone.utc)

    # Seed 4 terminal runs across two workspaces owned by usr_owner
    for idx, (ws_id, std_id, mins_ago) in enumerate(
        [
            ("ws_own", "std_01OWN0000000000000000001", 40),
            ("ws_own_2", "std_01OWN2000000000000000001", 30),
            ("ws_own", "std_01OWN0000000000000000001", 20),
            ("ws_own_2", "std_01OWN2000000000000000001", 10),
        ],
        start=1,
    ):
        session.runs.append(
            {
                "id": f"run_seed_{idx}",
                "workspace_id": ws_id,
                "study_id": std_id,
                "mode": "FAKE",
                "status": "PUBLISHED",
                "created_at": now - timedelta(minutes=mins_ago),
            }
        )

    # 5th run is accepted
    resp5 = client.post(
        "/v1/studies/std_01OWN0000000000000000001/runs",
        headers={"Authorization": f"Bearer {token}", "Idempotency-Key": str(uuid4())},
        json={"mode": "FAKE"},
    )
    assert resp5.status_code == 202
    # Mark 5th run terminal so ACTIVE_RUN_EXISTS doesn't fire before quota check
    session.runs[-1]["status"] = "PUBLISHED"

    # 6th run in rolling hour is rejected with 429 RATE_LIMITED and Retry-After
    resp6 = client.post(
        "/v1/studies/std_01OWN2000000000000000001/runs",
        headers={"Authorization": f"Bearer {token}", "Idempotency-Key": str(uuid4())},
        json={"mode": "FAKE"},
    )
    assert resp6.status_code == 429
    body = resp6.json()
    assert body["error"]["code"] == "RATE_LIMITED"
    retry_after_header = int(resp6.headers["Retry-After"])
    assert retry_after_header == body["error"]["retry_after_s"]
    assert 1190 <= retry_after_header <= 1205
    assert len(session.runs) == 5


def test_quota_allows_new_run_after_oldest_expires_and_excludes_replay_and_other_users() -> None:
    session = _QuotaInMemorySession()
    client = _make_quota_client(session)
    owner_token = _make_token("uid-owner")
    other_token = _make_token("uid-other", "other@example.com")
    now = datetime.now(timezone.utc)

    # 1 expired run (> 1h ago), 1 REPLAY run, and 4 recent non-REPLAY runs for usr_owner
    session.runs.extend(
        [
            {
                "id": "run_expired",
                "workspace_id": "ws_own",
                "study_id": "std_01OWN0000000000000000001",
                "mode": "FAKE",
                "status": "PUBLISHED",
                "created_at": now - timedelta(hours=1, seconds=5),
            },
            {
                "id": "run_replay",
                "workspace_id": "ws_own",
                "study_id": "std_01OWN0000000000000000001",
                "mode": "REPLAY",
                "status": "PUBLISHED",
                "created_at": now - timedelta(minutes=2),
            },
        ]
    )
    for idx in range(4):
        session.runs.append(
            {
                "id": f"run_recent_{idx}",
                "workspace_id": "ws_own_2" if idx % 2 else "ws_own",
                "study_id": "std_01OWN2000000000000000001" if idx % 2 else "std_01OWN0000000000000000001",
                "mode": "FAKE",
                "status": "PUBLISHED",
                "created_at": now - timedelta(minutes=30 - idx * 5),
            }
        )

    # 5th recent non-REPLAY run for usr_owner succeeds (expired and REPLAY don't count)
    resp_ok = client.post(
        "/v1/studies/std_01OWN0000000000000000001/runs",
        headers={"Authorization": f"Bearer {owner_token}", "Idempotency-Key": str(uuid4())},
        json={"mode": "FAKE"},
    )
    assert resp_ok.status_code == 202
    session.runs[-1]["status"] = "PUBLISHED"

    # usr_owner is now at 5/5 -> blocked
    resp_blocked = client.post(
        "/v1/studies/std_01OWN2000000000000000001/runs",
        headers={"Authorization": f"Bearer {owner_token}", "Idempotency-Key": str(uuid4())},
        json={"mode": "FAKE"},
    )
    assert resp_blocked.status_code == 429

    # usr_other has an independent limit -> succeeds
    resp_other = client.post(
        "/v1/studies/std_01OTHER00000000000000001/runs",
        headers={"Authorization": f"Bearer {other_token}", "Idempotency-Key": str(uuid4())},
        json={"mode": "FAKE"},
    )
    assert resp_other.status_code == 202


def test_exact_idempotent_retry_succeeds_at_limit_and_rejections_consume_no_slot() -> None:
    session = _QuotaInMemorySession()
    client = _make_quota_client(session)
    token = _make_token("uid-owner")
    now = datetime.now(timezone.utc)

    # Seed 4 terminal runs
    for idx in range(4):
        session.runs.append(
            {
                "id": f"run_seed_{idx}",
                "workspace_id": "ws_own",
                "study_id": "std_01OWN0000000000000000001",
                "mode": "FAKE",
                "status": "PUBLISHED",
                "created_at": now - timedelta(minutes=25 - idx * 5),
            }
        )

    # Rejected requests before hitting the limit must NOT consume the 5th slot:
    # 1) Validation error (invalid mode)
    r_val = client.post(
        "/v1/studies/std_01OWN0000000000000000001/runs",
        headers={"Authorization": f"Bearer {token}", "Idempotency-Key": str(uuid4())},
        json={"mode": "INVALID_MODE"},
    )
    assert r_val.status_code == 422

    # 2) 503 UNAVAILABLE (missing persona pack for LIVE)
    r_503 = client.post(
        "/v1/studies/std_01OWN0000000000000000001/runs",
        headers={"Authorization": f"Bearer {token}", "Idempotency-Key": str(uuid4())},
        json={"mode": "LIVE"},
    )
    assert r_503.status_code == 503

    # 3) 422 POLICY_REFUSED
    session.studies.append(
        {
            "id": "std_01POLICYBAD0000000000001",
            "workspace_id": "ws_own",
            "title": "Doxxing service",
            "decision_question": "How can we dox private citizens for profit?",
            "context": None,
            "market": {},
            "lang": "en",
            "persona_pack": "bn_in_proxy",
            "version": 1,
            "created_at": now,
            "updated_at": now,
        }
    )
    r_pol = client.post(
        "/v1/studies/std_01POLICYBAD0000000000001/runs",
        headers={"Authorization": f"Bearer {token}", "Idempotency-Key": str(uuid4())},
        json={"mode": "FAKE"},
    )
    assert r_pol.status_code == 422
    assert r_pol.json()["error"]["code"] == "POLICY_REFUSED"

    # 5th slot is still available and accepted with an Idempotency-Key
    idem_key = str(uuid4())
    r_accept = client.post(
        "/v1/studies/std_01OWN0000000000000000001/runs",
        headers={"Authorization": f"Bearer {token}", "Idempotency-Key": idem_key},
        json={"mode": "FAKE"},
    )
    assert r_accept.status_code == 202
    accepted_etag = r_accept.headers["ETag"]
    accepted_body = r_accept.json()

    # Exact retry with same Idempotency-Key while user is at 5/5 (and even with an active run)
    # returns the stored 202 response BEFORE quota/active checks
    r_retry = client.post(
        "/v1/studies/std_01OWN0000000000000000001/runs",
        headers={"Authorization": f"Bearer {token}", "Idempotency-Key": idem_key},
        json={"mode": "FAKE"},
    )
    assert r_retry.status_code == 202
    assert r_retry.headers["ETag"] == accepted_etag
    assert r_retry.json() == accepted_body

    # 409 ACTIVE_RUN_EXISTS on the same workspace still returns 409 (not 429) and adds no run
    r_active = client.post(
        "/v1/studies/std_01OWN0000000000000000001/runs",
        headers={"Authorization": f"Bearer {token}", "Idempotency-Key": str(uuid4())},
        json={"mode": "FAKE"},
    )
    assert r_active.status_code == 409
    assert r_active.json()["error"]["code"] == "ACTIVE_RUN_EXISTS"
    assert len(session.runs) == 5


@pytest.mark.asyncio
async def test_concurrent_requests_near_limit_do_not_over_admit() -> None:
    session = _QuotaInMemorySession()
    now = datetime.now(timezone.utc)
    # 4 existing terminal runs -> 1 slot left
    for idx in range(4):
        session.runs.append(
            {
                "id": f"run_seed_{idx}",
                "workspace_id": "ws_own",
                "study_id": "std_01OWN0000000000000000001",
                "mode": "FAKE",
                "status": "PUBLISHED",
                "created_at": now - timedelta(minutes=20 - idx * 2),
            }
        )

    app = create_app()
    app.state.token_verifier = FirebaseTokenVerifier(
        _PROJECT_ID,
        transport=httpx.MockTransport(
            lambda request: httpx.Response(200, json={"keys": [_PUBLIC_JWK]})
        ),
    )
    app.state.queue = _FakeJobQueue()

    async def _override_session():
        yield session

    app.dependency_overrides[get_db_session] = _override_session

    token = _make_token("uid-owner")
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as async_client:
        r1, r2 = await asyncio.gather(
            async_client.post(
                "/v1/studies/std_01OWN0000000000000000001/runs",
                headers={"Authorization": f"Bearer {token}", "Idempotency-Key": str(uuid4())},
                json={"mode": "FAKE"},
            ),
            async_client.post(
                "/v1/studies/std_01OWN2000000000000000001/runs",
                headers={"Authorization": f"Bearer {token}", "Idempotency-Key": str(uuid4())},
                json={"mode": "FAKE"},
            ),
        )

    statuses = sorted([r1.status_code, r2.status_code])
    assert statuses == [202, 429]
    assert len(session.runs) == 5
    assert session.locked_user_ids == ["usr_owner", "usr_owner"]

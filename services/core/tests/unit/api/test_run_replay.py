"""Unit tests for POST /v1/runs/{id}:replay (Ticket 07)."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
import time
from typing import Any
from uuid import UUID, uuid4

from cryptography.hazmat.primitives.asymmetric import rsa
import httpx
import jwt
from jwt.algorithms import RSAAlgorithm
import pytest
from sqlalchemy.sql.dml import Delete, Insert, Update
from sqlalchemy.sql.selectable import Select

from bebshax.api.auth.verifier import FirebaseTokenVerifier
from bebshax.api.db import get_db_session
from bebshax.data.models.runs import ACTIVE_STATES
from bebshax.domain.runs.expiry import expire_run_recordings
from bebshax.obs.health import create_app

_PROJECT_ID = "bebshax-unit-proj"
_KID = "unit-kid-1"
_PRIVATE_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
_PUBLIC_JWK = {
    **json.loads(RSAAlgorithm.to_jwk(_PRIVATE_KEY.public_key())),
    "kid": _KID,
    "use": "sig",
    "alg": "RS256",
}


def _make_token(sub: str = "uid-owner", email: str = "owner@example.com") -> str:
    now = int(time.time())
    return jwt.encode(
        {
            "aud": _PROJECT_ID,
            "iss": f"https://securetoken.google.com/{_PROJECT_ID}",
            "sub": sub,
            "email": email,
            "iat": now - 10,
            "exp": now + 3600,
        },
        _PRIVATE_KEY,
        algorithm="RS256",
        headers={"kid": _KID},
    )


def _sample_source_events(
    run_id: str = "run_01SRC0000000000000000001",
    workspace_id: str = "ws_owner",
    mode: str = "FAKE",
    terminal_type: str = "run.completed",
    terminal_status: str = "PUBLISHED",
) -> list[dict[str, Any]]:
    t0 = datetime(2026, 12, 13, 10, 0, 0, tzinfo=timezone.utc)
    return [
        {
            "workspace_id": workspace_id,
            "run_id": run_id,
            "seq": 1,
            "schema_version": 1,
            "ts": t0,
            "mode": mode,
            "type": "run.status_changed",
            "node": None,
            "payload": {"from": "PLANNING", "to": terminal_status},
        },
        {
            "workspace_id": workspace_id,
            "run_id": run_id,
            "seq": 2,
            "schema_version": 1,
            "ts": t0 + timedelta(seconds=2),
            "mode": mode,
            "type": terminal_type,
            "node": None,
            "payload": {"status": terminal_status},
        },
    ]


class _FakeMappings:
    def __init__(self, rows: list[dict[str, Any]]) -> None:
        self._rows = rows

    def one(self) -> dict[str, Any]:
        assert len(self._rows) == 1
        return self._rows[0]

    def one_or_none(self) -> dict[str, Any] | None:
        return self._rows[0] if self._rows else None

    def all(self) -> list[dict[str, Any]]:
        return list(self._rows)


class _FakeResult:
    def __init__(self, rows: list[dict[str, Any]]) -> None:
        self._rows = rows

    def mappings(self) -> _FakeMappings:
        return _FakeMappings(self._rows)

    def scalar_one_or_none(self) -> Any:
        if not self._rows:
            return None
        return next(iter(self._rows[0].values()))


class _FakeTx:
    def __init__(self, session: "_ReplayApiSession") -> None:
        self._session = session

    async def __aenter__(self) -> "_FakeTx":
        self._session._in_tx = True
        return self

    async def __aexit__(self, exc_type, exc, tb) -> None:
        self._session._in_tx = False


class _ReplayApiSession:
    def __init__(self) -> None:
        now = datetime(2026, 12, 13, 12, 0, 0, tzinfo=timezone.utc)
        self._now = now
        self.users = [
            {"id": "usr_owner", "firebase_uid": "uid-owner"},
            {"id": "usr_other", "firebase_uid": "uid-other"},
        ]
        self.workspaces = [
            {"id": "ws_owner", "owner_user_id": "usr_owner", "kind": "PERSONAL"},
            {"id": "ws_demo", "owner_user_id": "usr_owner", "kind": "DEMO"},
            {"id": "ws_other", "owner_user_id": "usr_other", "kind": "PERSONAL"},
        ]
        self.runs: dict[str, dict[str, Any]] = {
            "run_01SRC0000000000000000001": {
                "id": "run_01SRC0000000000000000001",
                "workspace_id": "ws_owner",
                "study_id": "std_01",
                "pack_id": "ppk_bn_in_fake",
                "study_snapshot": {
                    "title": "Test Study",
                    "decision_question": "Launch?",
                    "context": "Context",
                    "lang": "en",
                    "persona_pack": "bn_in_proxy",
                    "pack_id": "ppk_bn_in_fake",
                    "pack_version": 1,
                    "market": "Bangladesh",
                    "scenarios": [{"id": "scn_1", "label": "A", "description": "Desc"}],
                    "source_ids": [],
                },
                "mode": "FAKE",
                "status": "PUBLISHED",
                "seed": 42,
                "plan": {"hypotheses": [{"id": "h1", "text": "H1"}]},
                "plan_version": 1,
                "budget": {"max_usd": 5.0, "max_calls": 400, "max_tokens": 2000000},
                "usage": {"calls": 12, "tokens_in": 1000, "tokens_out": 500, "est_cost_usd": 0.01},
                "degraded": True,
                "failure": None,
                "cancel_requested": False,
                "replayed_from_run_id": None,
                "version": 4,
                "event_seq": 2,
                "created_at": now - timedelta(hours=2),
                "updated_at": now - timedelta(hours=1),
            },
        }
        self.run_events: list[dict[str, Any]] = _sample_source_events()
        self.idempotency: dict[tuple[str, UUID], dict[str, Any]] = {}
        self.dispatches: list[dict[str, Any]] = []
        self._in_tx = False
        self._seq_counter = 0

    def in_transaction(self) -> bool:
        return self._in_tx

    def begin(self) -> _FakeTx:
        return _FakeTx(self)

    async def commit(self) -> None:
        self._in_tx = False

    async def rollback(self) -> None:
        self._in_tx = False

    async def execute(self, stmt: Any) -> _FakeResult:
        sql = str(stmt)
        params = stmt.compile().params

        if isinstance(stmt, Select):
            if "JOIN workspace" in sql:
                uid = next((v for k, v in params.items() if "firebase_uid" in k), None)
                run_id = next((v for k, v in params.items() if k.startswith("id")), None)
                user = next((u for u in self.users if u["firebase_uid"] == uid), None)
                run = self.runs.get(run_id)
                if user is None or run is None:
                    return _FakeResult([])
                ws = next((w for w in self.workspaces if w["id"] == run["workspace_id"]), None)
                if ws is None or (ws["kind"] != "DEMO" and ws["owner_user_id"] != user["id"]):
                    return _FakeResult([])
                return _FakeResult([{"workspace_id": ws["id"], "kind": ws["kind"], "user_id": user["id"]}])
            if "FROM \"user\"" in sql or "FROM user " in sql:
                uid = next((v for k, v in params.items() if "firebase_uid" in k), None)
                if uid is not None:
                    return _FakeResult([u for u in self.users if u["firebase_uid"] == uid])
                user_id = next((v for k, v in params.items() if "id" in k), None)
                return _FakeResult([u for u in self.users if u["id"] == user_id])
            if "FROM workspace" in sql:
                owner = next((v for k, v in params.items() if "owner_user_id" in k), None)
                if owner is not None:
                    return _FakeResult([w for w in self.workspaces if w["owner_user_id"] == owner])
                ws_id = next((v for k, v in params.items() if "id" in k), None)
                return _FakeResult([w for w in self.workspaces if w["id"] == ws_id])
            if "FROM api_idempotency" in sql:
                ws_id = next((v for k, v in params.items() if "workspace_id" in k), None)
                key = next((v for k, v in params.items() if "key" in k), None)
                row = self.idempotency.get((ws_id, key))
                if row is not None and row["expires_at"] > datetime.now(timezone.utc):
                    return _FakeResult([dict(row)])
                return _FakeResult([])
            if "FROM run_event" in sql:
                ws_id = next((v for k, v in params.items() if "workspace_id" in k), None)
                run_id = next((v for k, v in params.items() if "run_id" in k), None)
                rows = [
                    dict(ev)
                    for ev in self.run_events
                    if ev["workspace_id"] == ws_id and ev["run_id"] == run_id
                ]
                rows.sort(key=lambda e: e["seq"])
                return _FakeResult(rows)
            if "FROM run " in sql or "FROM run\n" in sql:
                ws_id = next((v for k, v in params.items() if "workspace_id" in k), None)
                if "replayed_from_run_id =" in sql:
                    src_id = next((v for k, v in params.items() if "replayed_from_run_id" in k), None)
                    matches = [
                        {"id": r["id"]}
                        for r in self.runs.values()
                        if r["workspace_id"] == ws_id
                        and r.get("replayed_from_run_id") == src_id
                        and r["mode"] == "REPLAY"
                        and r["status"] in ACTIVE_STATES
                    ]
                    return _FakeResult(matches[:1])
                run_id = next((v for k, v in params.items() if k.startswith("id")), None)
                if run_id is not None:
                    row = self.runs.get(run_id)
                    if row is not None and (ws_id is None or row["workspace_id"] == ws_id):
                        return _FakeResult([dict(row)])
                    return _FakeResult([])
                if "terminal_at" in sql:
                    cutoff = next((v for v in params.values() if isinstance(v, datetime)), None)
                    candidates = [
                        {"workspace_id": r["workspace_id"], "id": r["id"]}
                        for r in self.runs.values()
                        if r["status"] not in ACTIVE_STATES
                        and r.get("terminal_at") is not None
                        and r.get("recording_expired_at") is None
                        and (cutoff is None or r["terminal_at"] <= cutoff)
                    ]
                    return _FakeResult(candidates)
                # Active run check
                active_statuses = next(
                    (v for k, v in params.items() if "status" in k and isinstance(v, (list, tuple))),
                    ("PLANNING", "AWAITING_APPROVAL", "QUEUED", "RUNNING", "VERIFYING"),
                )
                active = [
                    {"id": r["id"]}
                    for r in self.runs.values()
                    if r["workspace_id"] == ws_id and r["status"] in active_statuses
                ]
                return _FakeResult(active[:1])
            return _FakeResult([])

        if isinstance(stmt, Delete):
            ws_id = next((v for k, v in params.items() if "workspace_id" in k), None)
            run_id = next((v for k, v in params.items() if "run_id" in k), None)
            before = len(self.run_events)
            self.run_events = [
                e for e in self.run_events if not (e["workspace_id"] == ws_id and e["run_id"] == run_id)
            ]
            return _FakeResult([])

        if isinstance(stmt, Insert):
            table = stmt.table.name
            if table == "run":
                self._seq_counter += 1
                row = {
                    "id": params.get("id") or f"run_01RPL{self._seq_counter:021d}",
                    "workspace_id": params["workspace_id"],
                    "study_id": params["study_id"],
                    "pack_id": params["pack_id"],
                    "study_snapshot": params["study_snapshot"],
                    "mode": params["mode"],
                    "status": params["status"],
                    "seed": params["seed"],
                    "plan": params.get("plan"),
                    "plan_version": params.get("plan_version", 0),
                    "budget": params["budget"],
                    "usage": params["usage"],
                    "degraded": params.get("degraded", False),
                    "failure": params.get("failure"),
                    "cancel_requested": params.get("cancel_requested", False),
                    "replayed_from_run_id": params.get("replayed_from_run_id"),
                    "version": params.get("version", 1),
                    "event_seq": params.get("event_seq", 0),
                    "created_at": self._now,
                    "updated_at": self._now,
                }
                self.runs[row["id"]] = row
                return _FakeResult([dict(row)])
            if table == "run_dispatch":
                row = {
                    "id": params.get("id") or uuid4(),
                    "workspace_id": params["workspace_id"],
                    "run_id": params["run_id"],
                    "phase": params["phase"],
                    "job_kind": params["job_kind"],
                    "idempotency_key": params["idempotency_key"],
                    "payload": params["payload"],
                    "job_id": None,
                    "dispatched_at": None,
                    "created_at": self._now,
                }
                self.dispatches.append(row)
                return _FakeResult([dict(row)])
            if table == "api_idempotency":
                row = {
                    "workspace_id": params["workspace_id"],
                    "key": params["key"],
                    "study_id": params["study_id"],
                    "endpoint": params["endpoint"],
                    "request_hash": params["request_hash"],
                    "response_status": params["response_status"],
                    "response_body": params["response_body"],
                    "response_etag": params.get("response_etag"),
                    "expires_at": params["expires_at"],
                }
                self.idempotency[(row["workspace_id"], row["key"])] = row
                return _FakeResult([dict(row)])
            return _FakeResult([])

        if isinstance(stmt, Update):
            table = stmt.table.name
            if table == "run":
                run_id = next((v for k, v in params.items() if k.startswith("id_") or k == "id"), None)
                row = self.runs.get(run_id or "")
                if row is not None and "recording_expired_at" in params:
                    row["recording_expired_at"] = params["recording_expired_at"]
                return _FakeResult([])
            if table == "run_dispatch":
                dispatch_id = next((v for k, v in params.items() if "id_1" in k or k == "id"), None)
                for d in self.dispatches:
                    if d["id"] == dispatch_id:
                        d["job_id"] = params.get("job_id")
                        d["dispatched_at"] = params.get("dispatched_at")
                return _FakeResult([{"job_id": params.get("job_id")}])
        return _FakeResult([])


class _FakeQueue:
    def __init__(self) -> None:
        self.enqueued: list[dict[str, Any]] = []

    async def enqueue(
        self,
        kind: str,
        payload: dict[str, Any],
        *,
        idempotency_key: str | None = None,
        run_id: str | None = None,
    ) -> Any:
        job_id = uuid4()
        self.enqueued.append(
            {
                "id": job_id,
                "kind": kind,
                "payload": payload,
                "idempotency_key": idempotency_key,
                "run_id": run_id,
            }
        )
        return type("FakeJob", (), {"id": job_id})()


def _make_app(session: _ReplayApiSession, queue: _FakeQueue | None = None):
    app = create_app()
    app.state.token_verifier = FirebaseTokenVerifier(
        _PROJECT_ID,
        transport=httpx.MockTransport(
            lambda request: httpx.Response(200, json={"keys": [_PUBLIC_JWK]})
        ),
    )
    app.state.queue = queue
    async def _override_db():
        yield session
    app.dependency_overrides[get_db_session] = _override_db
    return app


@pytest.mark.asyncio
async def test_replay_creates_queued_run_and_exact_retry_returns_original_201() -> None:
    session = _ReplayApiSession()
    queue = _FakeQueue()
    app = _make_app(session, queue)
    token = _make_token()
    idem_key = str(uuid4())

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://testserver",
    ) as client:
        resp = await client.post(
            "/v1/runs/run_01SRC0000000000000000001:replay",
            headers={"Authorization": f"Bearer {token}", "Idempotency-Key": idem_key},
        )
        assert resp.status_code == 201
        assert resp.headers.get("ETag") == '"1"'
        body = resp.json()
        assert body["mode"] == "REPLAY"
        assert body["status"] == "QUEUED"
        assert body["replayed_from_run_id"] == "run_01SRC0000000000000000001"
        assert body["study_id"] == "std_01"
        assert body["seed"] == 42
        assert body["degraded"] is True
        assert body["last_seq"] == 0
        assert body["version"] == 1
        assert body["usage"]["calls"] == 0

        assert len(session.dispatches) == 1
        assert session.dispatches[0]["phase"] == "replay"
        assert session.dispatches[0]["job_kind"] == "run.replay"
        assert len(queue.enqueued) == 1
        assert queue.enqueued[0]["kind"] == "run.replay"

        # Simulate Replay materializing to PUBLISHED with version=2, last_seq=2
        replay_run = session.runs[body["id"]]
        replay_run["status"] = "PUBLISHED"
        replay_run["version"] = 2
        replay_run["event_seq"] = 2

        # Exact retry returns original 201, body, and ETag
        retry = await client.post(
            "/v1/runs/run_01SRC0000000000000000001:replay",
            headers={"Authorization": f"Bearer {token}", "Idempotency-Key": idem_key},
        )
        assert retry.status_code == 201
        assert retry.headers.get("ETag") == '"1"'
        assert retry.json() == body
        assert len(queue.enqueued) == 1


@pytest.mark.asyncio
async def test_replay_accepts_failed_and_cancelled_sources() -> None:
    session = _ReplayApiSession()
    src = session.runs["run_01SRC0000000000000000001"]
    session.runs["run_01FAIL000000000000000001"] = {
        **src,
        "id": "run_01FAIL000000000000000001",
        "mode": "LIVE",
        "status": "FAILED_PROVIDER",
        "failure": {"code": "PROVIDER_ERROR", "message": "upstream timeout"},
        "degraded": False,
    }
    session.run_events.extend(
        _sample_source_events(
            run_id="run_01FAIL000000000000000001",
            mode="LIVE",
            terminal_type="run.failed",
            terminal_status="FAILED_PROVIDER",
        )
    )
    session.runs["run_01CANC000000000000000001"] = {
        **src,
        "id": "run_01CANC000000000000000001",
        "mode": "LOCAL",
        "status": "CANCELLED",
        "degraded": False,
    }
    session.run_events.extend(
        _sample_source_events(
            run_id="run_01CANC000000000000000001",
            mode="LOCAL",
            terminal_type="run.cancelled",
            terminal_status="CANCELLED",
        )
    )

    app = _make_app(session, _FakeQueue())
    token = _make_token()
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://testserver",
    ) as client:
        r1 = await client.post(
            "/v1/runs/run_01FAIL000000000000000001:replay",
            headers={"Authorization": f"Bearer {token}", "Idempotency-Key": str(uuid4())},
        )
        assert r1.status_code == 201
        # Release active slot so second replay can be created
        session.runs[r1.json()["id"]]["status"] = "FAILED_PROVIDER"

        r2 = await client.post(
            "/v1/runs/run_01CANC000000000000000001:replay",
            headers={"Authorization": f"Bearer {token}", "Idempotency-Key": str(uuid4())},
        )
        assert r2.status_code == 201
        assert r2.json()["replayed_from_run_id"] == "run_01CANC000000000000000001"


@pytest.mark.asyncio
async def test_replay_rejects_active_nested_missing_and_incomplete_recordings() -> None:
    session = _ReplayApiSession()
    src = session.runs["run_01SRC0000000000000000001"]

    # Active source
    session.runs["run_01ACT0000000000000000001"] = {
        **src,
        "id": "run_01ACT0000000000000000001",
        "status": "AWAITING_APPROVAL",
    }
    # Nested REPLAY source
    session.runs["run_01RPLSRC0000000000000001"] = {
        **src,
        "id": "run_01RPLSRC0000000000000001",
        "mode": "REPLAY",
        "status": "PUBLISHED",
    }
    # Missing events (event_seq == 0)
    session.runs["run_01EMPTY00000000000000001"] = {
        **src,
        "id": "run_01EMPTY00000000000000001",
        "event_seq": 0,
    }
    # Incomplete (no terminal event)
    session.runs["run_01INC0000000000000000001"] = {
        **src,
        "id": "run_01INC0000000000000000001",
        "event_seq": 1,
    }
    session.run_events.append(
        _sample_source_events(run_id="run_01INC0000000000000000001")[0]
    )

    app = _make_app(session, _FakeQueue())
    token = _make_token()
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://testserver",
    ) as client:
        for bad_id in (
            "run_01ACT0000000000000000001",
            "run_01RPLSRC0000000000000001",
            "run_01EMPTY00000000000000001",
            "run_01INC0000000000000000001",
        ):
            resp = await client.post(
                f"/v1/runs/{bad_id}:replay",
                headers={"Authorization": f"Bearer {token}", "Idempotency-Key": str(uuid4())},
            )
            assert resp.status_code == 409, f"expected 409 for {bad_id}, got {resp.status_code}"
            assert resp.json()["error"]["code"] == "INVALID_STATE"


@pytest.mark.asyncio
async def test_replay_workspace_scoping_demo_readonly_active_slot_and_readonly_mutations() -> None:
    session = _ReplayApiSession()
    src = session.runs["run_01SRC0000000000000000001"]
    session.runs["run_01DEMO000000000000000001"] = {
        **src,
        "id": "run_01DEMO000000000000000001",
        "workspace_id": "ws_demo",
    }
    session.run_events.extend(
        _sample_source_events(run_id="run_01DEMO000000000000000001", workspace_id="ws_demo")
    )

    app = _make_app(session, _FakeQueue())
    owner_token = _make_token("uid-owner", "owner@example.com")
    other_token = _make_token("uid-other", "other@example.com")

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://testserver",
    ) as client:
        # Cross-workspace 404
        r_cross = await client.post(
            "/v1/runs/run_01SRC0000000000000000001:replay",
            headers={"Authorization": f"Bearer {other_token}", "Idempotency-Key": str(uuid4())},
        )
        assert r_cross.status_code == 404

        # DEMO workspace write -> 403 READ_ONLY_WORKSPACE
        r_demo = await client.post(
            "/v1/runs/run_01DEMO000000000000000001:replay",
            headers={"Authorization": f"Bearer {owner_token}", "Idempotency-Key": str(uuid4())},
        )
        assert r_demo.status_code == 403
        assert r_demo.json()["error"]["code"] == "READ_ONLY_WORKSPACE"

        # Create queued Replay
        idem_key = str(uuid4())
        r_ok = await client.post(
            "/v1/runs/run_01SRC0000000000000000001:replay",
            headers={"Authorization": f"Bearer {owner_token}", "Idempotency-Key": idem_key},
        )
        assert r_ok.status_code == 201
        replay_id = r_ok.json()["id"]

        # Active slot occupied -> 409 ACTIVE_RUN_EXISTS
        r_conflict = await client.post(
            "/v1/runs/run_01SRC0000000000000000001:replay",
            headers={"Authorization": f"Bearer {owner_token}", "Idempotency-Key": str(uuid4())},
        )
        assert r_conflict.status_code == 409
        assert r_conflict.json()["error"]["code"] == "ACTIVE_RUN_EXISTS"

        # Queued REPLAY cannot be approved or cancelled -> 409 INVALID_STATE
        r_approve = await client.post(
            f"/v1/runs/{replay_id}:approve",
            headers={
                "Authorization": f"Bearer {owner_token}",
                "Idempotency-Key": str(uuid4()),
                "If-Match": '"1"',
            },
            json={
                "plan": {
                    "hypotheses": [{"id": "h1", "text": "H1"}],
                    "questions": [{
                        "id": "q1", "text": "Q1", "paraphrase": "P1",
                        "kind": "LIKERT5", "hypothesis_id": "h1",
                    }],
                    "evidence_queries": ["q"],
                    "probes": [{"id": "p1", "hypothesis_id": "h1", "text": "P"}],
                    "panel_spec": {"size": 8, "min_personas": 8, "facets": {}},
                    "sensitivity": {"enabled": False, "variants": []},
                },
                "plan_version": 1,
            },
        )
        assert r_approve.status_code == 409
        assert r_approve.json()["error"]["code"] == "INVALID_STATE"

        r_cancel = await client.post(
            f"/v1/runs/{replay_id}:cancel",
            headers={
                "Authorization": f"Bearer {owner_token}",
                "Idempotency-Key": str(uuid4()),
                "If-Match": '"1"',
            },
        )
        assert r_cancel.status_code == 409
        assert r_cancel.json()["error"]["code"] == "INVALID_STATE"


@pytest.mark.asyncio
async def test_replay_expired_source_returns_409_and_preserves_run_snapshot() -> None:
    session = _ReplayApiSession()
    src_id = "run_01SRC0000000000000000001"
    session.runs[src_id]["terminal_at"] = datetime(2026, 11, 1, 10, 0, 0, tzinfo=timezone.utc)
    session.runs[src_id]["recording_expired_at"] = datetime(2026, 12, 2, 10, 0, 0, tzinfo=timezone.utc)
    session.run_events = [e for e in session.run_events if e["run_id"] != src_id]

    app = _make_app(session, _FakeQueue())
    token = _make_token("uid-owner", "owner@example.com")

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://testserver",
    ) as client:
        r_replay = await client.post(
            f"/v1/runs/{src_id}:replay",
            headers={"Authorization": f"Bearer {token}", "Idempotency-Key": str(uuid4())},
        )
        assert r_replay.status_code == 409
        body = r_replay.json()["error"]
        assert body["code"] == "INVALID_STATE"
        assert "expired" in body["message"].lower()

        # Run snapshot is still inspectable after recording expires
        r_get = await client.get(
            f"/v1/runs/{src_id}",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert r_get.status_code == 200
        assert r_get.json()["id"] == src_id
        assert r_get.json()["status"] == "PUBLISHED"


@pytest.mark.asyncio
async def test_replay_acceptance_and_expiry_both_orderings() -> None:
    now = datetime(2026, 12, 13, 18, 0, 0, tzinfo=timezone.utc)
    token = _make_token("uid-owner", "owner@example.com")
    src_id = "run_01SRC0000000000000000001"

    # Ordering 1: expiry wins first -> Replay acceptance returns 409 INVALID_STATE
    s1 = _ReplayApiSession()
    s1.runs[src_id]["terminal_at"] = now - timedelta(days=31)
    s1.runs[src_id]["recording_expired_at"] = None
    assert await expire_run_recordings(s1, now=now) == 1
    assert s1.runs[src_id]["recording_expired_at"] == now

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=_make_app(s1, _FakeQueue())),
        base_url="http://testserver",
    ) as client1:
        r_after_expiry = await client1.post(
            f"/v1/runs/{src_id}:replay",
            headers={"Authorization": f"Bearer {token}", "Idempotency-Key": str(uuid4())},
        )
        assert r_after_expiry.status_code == 409
        assert r_after_expiry.json()["error"]["code"] == "INVALID_STATE"

    # Ordering 2: Replay acceptance wins first -> source protected until Replay is terminal
    s2 = _ReplayApiSession()
    s2.runs[src_id]["terminal_at"] = now - timedelta(days=31)
    s2.runs[src_id]["recording_expired_at"] = None

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=_make_app(s2, _FakeQueue())),
        base_url="http://testserver",
    ) as client2:
        r_accept = await client2.post(
            f"/v1/runs/{src_id}:replay",
            headers={"Authorization": f"Bearer {token}", "Idempotency-Key": str(uuid4())},
        )
        assert r_accept.status_code == 201
        replay_id = r_accept.json()["id"]

        # Sweep while Replay is QUEUED -> source is protected
        assert await expire_run_recordings(s2, now=now) == 0
        assert s2.runs[src_id]["recording_expired_at"] is None
        assert len([e for e in s2.run_events if e["run_id"] == src_id]) == 2

        # Once Replay reaches terminal (durable copy or terminal failure), expiry proceeds
        s2.runs[replay_id]["status"] = "PUBLISHED"
        s2.runs[replay_id]["terminal_at"] = now
        assert await expire_run_recordings(s2, now=now) == 1
        assert s2.runs[src_id]["recording_expired_at"] == now
        assert [e for e in s2.run_events if e["run_id"] == src_id] == []

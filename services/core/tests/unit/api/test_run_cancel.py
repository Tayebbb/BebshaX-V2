"""Unit tests for POST /v1/runs/{id}:cancel (Ticket 04)."""
from __future__ import annotations

from datetime import datetime, timezone
import json
import time
from typing import Any
from uuid import UUID, uuid4

from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient
import httpx
import jwt
from jwt.algorithms import RSAAlgorithm
from sqlalchemy.sql.dml import Insert, Update
from sqlalchemy.sql.selectable import Select

from bebshax.api.auth.verifier import FirebaseTokenVerifier
from bebshax.api.db import get_db_session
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
    def __init__(self, session: "_CancelSession", *, nested: bool = False) -> None:
        self._session = session
        self._nested = nested

    async def __aenter__(self) -> "_FakeTx":
        if not self._nested:
            self._session._in_tx = True
        return self

    async def __aexit__(self, exc_type, exc, tb) -> None:
        if not self._nested:
            self._session._in_tx = False


class _FakeJob:
    def __init__(
        self,
        job_id: UUID,
        kind: str,
        payload: dict[str, Any],
        idempotency_key: str | None,
        run_id: str | None,
        status: str = "queued",
    ) -> None:
        self.id = job_id
        self.kind = kind
        self.payload = payload
        self.idempotency_key = idempotency_key
        self.run_id = run_id
        self.status = status
        self.cancel_requested = False


class _FakeJobQueue:
    def __init__(self) -> None:
        self.jobs: dict[UUID, _FakeJob] = {}
        self.cancel_calls: list[UUID] = []

    def add_job(
        self,
        kind: str,
        *,
        run_id: str,
        status: str = "queued",
        job_id: UUID | None = None,
    ) -> _FakeJob:
        jid = job_id or uuid4()
        job = _FakeJob(jid, kind, {"run_id": run_id}, f"{kind}:{run_id}:1", run_id, status=status)
        self.jobs[jid] = job
        return job

    async def cancel(self, job_id: UUID | str) -> _FakeJob | None:
        uid = job_id if isinstance(job_id, UUID) else UUID(str(job_id))
        self.cancel_calls.append(uid)
        job = self.jobs.get(uid)
        if job is None:
            return None
        if job.status == "queued":
            job.status = "cancelled"
            job.cancel_requested = True
        elif job.status == "running":
            job.cancel_requested = True
        return job


class _CancelSession:
    def __init__(self) -> None:
        self._in_tx = False
        now = datetime.now(timezone.utc)
        self.workspaces = {
            "ws_1": {"id": "ws_1", "owner_user_id": "usr_1", "kind": "PERSONAL"},
            "ws_demo": {"id": "ws_demo", "owner_user_id": "usr_demo", "kind": "DEMO"},
            "ws_other": {"id": "ws_other", "owner_user_id": "usr_2", "kind": "PERSONAL"},
        }
        self.users = {
            "usr_1": {"id": "usr_1", "firebase_uid": "uid-owner"},
            "usr_2": {"id": "usr_2", "firebase_uid": "uid-other"},
        }
        self.runs: dict[str, dict[str, Any]] = {
            "run_paused": {
                "id": "run_paused",
                "workspace_id": "ws_1",
                "study_id": "std_1",
                "pack_id": "ppk_1",
                "study_snapshot": {"study_id": "std_1", "scenarios": []},
                "mode": "FAKE",
                "status": "AWAITING_APPROVAL",
                "seed": 42,
                "plan": None,
                "plan_version": 1,
                "budget": {"max_usd": 5.0, "max_calls": 220, "max_tokens": 600000},
                "usage": {"calls": 1, "tokens_in": 100, "tokens_out": 0, "est_cost_usd": 0.0},
                "degraded": False,
                "failure": None,
                "cancel_requested": False,
                "replayed_from_run_id": None,
                "version": 2,
                "event_seq": 2,
                "created_at": now,
                "updated_at": now,
            }
        }
        self.events: list[dict[str, Any]] = [
            {"run_id": "run_paused", "workspace_id": "ws_1", "seq": 1, "type": "run.status_changed", "node": None, "payload": {"from": "PLANNING", "to": "AWAITING_APPROVAL"}, "mode": "FAKE", "ts": now, "dedupe_key": "status:PLANNING->AWAITING_APPROVAL"},
            {"run_id": "run_paused", "workspace_id": "ws_1", "seq": 2, "type": "node.started", "node": "await_approval", "payload": {}, "mode": "FAKE", "ts": now, "dedupe_key": "await_approval:started"},
        ]
        self.idempotency: dict[tuple[str, UUID], dict[str, Any]] = {}
        self.dispatches: list[dict[str, Any]] = []

    def in_transaction(self) -> bool:
        return self._in_tx

    def begin(self) -> _FakeTx:
        return _FakeTx(self, nested=False)

    def begin_nested(self) -> _FakeTx:
        return _FakeTx(self, nested=True)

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
                user = next((u for u in self.users.values() if u["firebase_uid"] == uid), None)
                run = self.runs.get(run_id)
                if user is None or run is None:
                    return _FakeResult([])
                ws = self.workspaces.get(run["workspace_id"])
                if ws is None or (ws["kind"] != "DEMO" and ws["owner_user_id"] != user["id"]):
                    return _FakeResult([])
                return _FakeResult([{"workspace_id": ws["id"], "kind": ws["kind"], "user_id": user["id"]}])
            if "FROM api_idempotency" in sql:
                ws_id = next((v for k, v in params.items() if "workspace_id" in k), None)
                key = next((v for k, v in params.items() if "key" in k), None)
                row = self.idempotency.get((ws_id, key))
                return _FakeResult([row] if row else [])
            if "FROM run_dispatch" in sql:
                run_id = next((v for k, v in params.items() if "run_id" in k), None)
                ws_id = next((v for k, v in params.items() if "workspace_id" in k), None)
                rows = [
                    d for d in self.dispatches
                    if d["run_id"] == run_id and (ws_id is None or d["workspace_id"] == ws_id)
                ]
                rows.sort(key=lambda d: d["created_at"], reverse=True)
                return _FakeResult(rows[:1] if "LIMIT" in sql else rows)
            if "FROM run_event" in sql:
                run_id = next((v for k, v in params.items() if "run_id" in k), None)
                dedupe_key = next((v for k, v in params.items() if "dedupe_key" in k), None)
                if dedupe_key is not None:
                    for ev in self.events:
                        if ev["run_id"] == run_id and ev["dedupe_key"] == dedupe_key:
                            return _FakeResult([{"seq": ev["seq"]}])
                    return _FakeResult([])
                rows = [e for e in self.events if e["run_id"] == run_id]
                return _FakeResult(sorted(rows, key=lambda e: e["seq"]))
            if "FROM run " in sql:
                run_id = next((v for k, v in params.items() if k.startswith("id")), None)
                ws_id = next((v for k, v in params.items() if "workspace_id" in k), None)
                row = self.runs.get(run_id)
                if row and (ws_id is None or row["workspace_id"] == ws_id):
                    return _FakeResult([dict(row)])
                return _FakeResult([])

        if isinstance(stmt, Update):
            if "UPDATE run " in sql:
                run_id = next((v for k, v in params.items() if k.startswith("id")), None)
                row = self.runs.get(run_id)
                if row is None:
                    return _FakeResult([])
                if "event_seq" in sql and "status" not in sql and "cancel_requested" not in sql:
                    row["event_seq"] += 1
                    return _FakeResult([{"event_seq": row["event_seq"]}])
                for field in ("status", "cancel_requested"):
                    if field in params:
                        row[field] = params[field]
                if "version" in sql:
                    row["version"] += 1
                return _FakeResult([dict(row)])
            if "UPDATE run_dispatch" in sql:
                dispatch_id = next((v for k, v in params.items() if k.startswith("id")), None)
                for d in self.dispatches:
                    if d["id"] == dispatch_id:
                        if "dispatched_at" in params:
                            d["dispatched_at"] = params["dispatched_at"]
                        return _FakeResult([d])
                return _FakeResult([])

        if isinstance(stmt, Insert):
            if "INSERT INTO run_event" in sql:
                run_id = params["run_id"]
                ev = {
                    "run_id": run_id,
                    "workspace_id": params["workspace_id"],
                    "seq": params["seq"],
                    "type": params["type"],
                    "node": params.get("node"),
                    "payload": params["payload"],
                    "mode": params["mode"],
                    "dedupe_key": params.get("dedupe_key"),
                    "ts": datetime.now(timezone.utc),
                }
                self.events.append(ev)
                return _FakeResult([ev])
            if "INSERT INTO api_idempotency" in sql:
                row = dict(params)
                self.idempotency[(row["workspace_id"], row["key"])] = row
                return _FakeResult([])

        raise AssertionError(f"Unhandled SQL: {sql}")


def _build_client(session: _CancelSession, queue: _FakeJobQueue | None = None) -> TestClient:
    app = create_app()
    app.state.token_verifier = FirebaseTokenVerifier(
        _PROJECT_ID,
        transport=httpx.MockTransport(lambda _req: httpx.Response(200, json={"keys": [_PUBLIC_JWK]})),
    )
    if queue is not None:
        app.state.queue = queue

    async def _override_session():
        yield session

    app.dependency_overrides[get_db_session] = _override_session
    return TestClient(app)


def test_cancel_paused_run_transitions_directly_to_cancelled() -> None:
    session = _CancelSession()
    client = _build_client(session)
    token = _make_token()
    idem = str(uuid4())

    resp = client.post(
        "/v1/runs/run_paused:cancel",
        headers={
            "Authorization": f"Bearer {token}",
            "Idempotency-Key": idem,
            "If-Match": '"2"',
        },
    )

    assert resp.status_code == 202, resp.text
    assert resp.headers["ETag"] == '"3"'
    body = resp.json()
    assert body["status"] == "CANCELLED"
    assert body["cancel_requested"] is True
    assert body["version"] == 3
    assert body["last_seq"] == 4
    types = [e["type"] for e in session.events if e["run_id"] == "run_paused"]
    assert types[-2:] == ["run.status_changed", "run.cancelled"]
    assert session.events[-2]["payload"] == {"from": "AWAITING_APPROVAL", "to": "CANCELLED"}
    assert session.events[-1]["payload"] == {"status": "CANCELLED"}


def test_cancel_unstarted_queued_run_cancels_job_and_transitions_to_cancelled() -> None:
    session = _CancelSession()
    queue = _FakeJobQueue()
    job = queue.add_job("run.execute", run_id="run_queued", status="queued")
    now = datetime.now(timezone.utc)
    session.runs["run_queued"] = {
        **session.runs["run_paused"],
        "id": "run_queued",
        "status": "QUEUED",
        "version": 3,
        "event_seq": 2,
    }
    session.dispatches.append(
        {
            "id": "rdp_1",
            "workspace_id": "ws_1",
            "run_id": "run_queued",
            "phase": "execute",
            "job_kind": "run.execute",
            "idempotency_key": "run.execute:run_queued:v3",
            "payload": {"run_id": "run_queued"},
            "job_id": job.id,
            "dispatched_at": now,
            "created_at": now,
        }
    )

    client = _build_client(session, queue=queue)
    resp = client.post(
        "/v1/runs/run_queued:cancel",
        headers={
            "Authorization": f"Bearer {_make_token()}",
            "Idempotency-Key": str(uuid4()),
            "If-Match": '"3"',
        },
    )

    assert resp.status_code == 202, resp.text
    assert resp.headers["ETag"] == '"4"'
    body = resp.json()
    assert body["status"] == "CANCELLED"
    assert body["cancel_requested"] is True
    assert queue.cancel_calls == [job.id]
    assert job.status == "cancelled"
    assert session.events[-1]["run_id"] == "run_queued"
    assert session.events[-1]["type"] == "run.cancelled"


def test_cancel_undispatched_planning_run_marks_dispatch_and_cancels_directly() -> None:
    session = _CancelSession()
    now = datetime.now(timezone.utc)
    session.runs["run_plan"] = {
        **session.runs["run_paused"],
        "id": "run_plan",
        "status": "PLANNING",
        "version": 1,
        "event_seq": 0,
    }
    session.dispatches.append(
        {
            "id": "rdp_plan",
            "workspace_id": "ws_1",
            "run_id": "run_plan",
            "phase": "plan",
            "job_kind": "run.plan",
            "idempotency_key": "run.plan:run_plan:1",
            "payload": {"run_id": "run_plan"},
            "job_id": None,
            "dispatched_at": None,
            "created_at": now,
        }
    )

    client = _build_client(session)
    resp = client.post(
        "/v1/runs/run_plan:cancel",
        headers={
            "Authorization": f"Bearer {_make_token()}",
            "Idempotency-Key": str(uuid4()),
            "If-Match": '"1"',
        },
    )

    assert resp.status_code == 202, resp.text
    assert resp.json()["status"] == "CANCELLED"
    assert session.dispatches[0]["dispatched_at"] is not None


def test_cancel_leased_running_or_planning_run_sets_cancel_requested() -> None:
    session = _CancelSession()
    queue = _FakeJobQueue()
    job = queue.add_job("run.execute", run_id="run_running", status="running")
    now = datetime.now(timezone.utc)
    session.runs["run_running"] = {
        **session.runs["run_paused"],
        "id": "run_running",
        "status": "RUNNING",
        "version": 4,
        "event_seq": 5,
    }
    session.dispatches.append(
        {
            "id": "rdp_run",
            "workspace_id": "ws_1",
            "run_id": "run_running",
            "phase": "execute",
            "job_kind": "run.execute",
            "idempotency_key": "run.execute:run_running:v4",
            "payload": {"run_id": "run_running"},
            "job_id": job.id,
            "dispatched_at": now,
            "created_at": now,
        }
    )

    client = _build_client(session, queue=queue)
    resp = client.post(
        "/v1/runs/run_running:cancel",
        headers={
            "Authorization": f"Bearer {_make_token()}",
            "Idempotency-Key": str(uuid4()),
            "If-Match": '"4"',
        },
    )

    assert resp.status_code == 202, resp.text
    assert resp.headers["ETag"] == '"5"'
    body = resp.json()
    assert body["status"] == "RUNNING"
    assert body["cancel_requested"] is True
    assert body["version"] == 5
    assert queue.cancel_calls == [job.id]
    assert job.cancel_requested is True
    assert job.status == "running"
    assert not any(e["run_id"] == "run_running" for e in session.events)


def test_cancel_leased_planning_run_keeps_planning_and_flags_cancel_requested() -> None:
    session = _CancelSession()
    queue = _FakeJobQueue()
    job = queue.add_job("run.plan", run_id="run_leased_plan", status="running")
    now = datetime.now(timezone.utc)
    session.runs["run_leased_plan"] = {
        **session.runs["run_paused"],
        "id": "run_leased_plan",
        "status": "PLANNING",
        "version": 1,
        "event_seq": 0,
    }
    session.dispatches.append(
        {
            "id": "rdp_lp",
            "workspace_id": "ws_1",
            "run_id": "run_leased_plan",
            "phase": "plan",
            "job_kind": "run.plan",
            "idempotency_key": "run.plan:run_leased_plan:1",
            "payload": {"run_id": "run_leased_plan"},
            "job_id": job.id,
            "dispatched_at": now,
            "created_at": now,
        }
    )

    client = _build_client(session, queue=queue)
    resp = client.post(
        "/v1/runs/run_leased_plan:cancel",
        headers={
            "Authorization": f"Bearer {_make_token()}",
            "Idempotency-Key": str(uuid4()),
            "If-Match": '"1"',
        },
    )

    assert resp.status_code == 202
    body = resp.json()
    assert body["status"] == "PLANNING"
    assert body["cancel_requested"] is True


def test_cancel_idempotency_replay_and_key_reuse_and_conflicts() -> None:
    session = _CancelSession()
    client = _build_client(session)
    token = _make_token()
    idem = str(uuid4())

    # 1. Stale If-Match -> 409 VERSION_CONFLICT
    stale = client.post(
        "/v1/runs/run_paused:cancel",
        headers={"Authorization": f"Bearer {token}", "Idempotency-Key": str(uuid4()), "If-Match": '"1"'},
    )
    assert stale.status_code == 409
    assert stale.json()["error"]["code"] == "VERSION_CONFLICT"

    # 2. Valid cancel
    first = client.post(
        "/v1/runs/run_paused:cancel",
        headers={"Authorization": f"Bearer {token}", "Idempotency-Key": idem, "If-Match": '"2"'},
    )
    assert first.status_code == 202

    # 3. Exact retry returns stored 202, body, and ETag even though Run is now CANCELLED v3
    retry = client.post(
        "/v1/runs/run_paused:cancel",
        headers={"Authorization": f"Bearer {token}", "Idempotency-Key": idem, "If-Match": '"2"'},
    )
    assert retry.status_code == 202
    assert retry.headers["ETag"] == first.headers["ETag"]
    assert retry.json() == first.json()

    # 4. Same Idempotency-Key with different If-Match -> 409 INVALID_STATE (key_reused)
    reused = client.post(
        "/v1/runs/run_paused:cancel",
        headers={"Authorization": f"Bearer {token}", "Idempotency-Key": idem, "If-Match": '"3"'},
    )
    assert reused.status_code == 409
    assert reused.json()["error"]["code"] == "INVALID_STATE"
    assert reused.json()["error"]["details"][0]["issue"] == "key_reused"

    # 5. New cancel on terminal CANCELLED Run with current version -> 409 INVALID_STATE
    terminal = client.post(
        "/v1/runs/run_paused:cancel",
        headers={"Authorization": f"Bearer {token}", "Idempotency-Key": str(uuid4()), "If-Match": '"3"'},
    )
    assert terminal.status_code == 409
    assert terminal.json()["error"]["code"] == "INVALID_STATE"


def test_cancel_scoping_demo_and_replay_guards() -> None:
    session = _CancelSession()
    session.runs["run_demo"] = {**session.runs["run_paused"], "id": "run_demo", "workspace_id": "ws_demo", "version": 1}
    session.runs["run_other"] = {**session.runs["run_paused"], "id": "run_other", "workspace_id": "ws_other", "version": 1}
    session.runs["run_replay"] = {**session.runs["run_paused"], "id": "run_replay", "mode": "REPLAY", "status": "QUEUED", "version": 1}

    client = _build_client(session)
    token = _make_token()

    # Cross-workspace -> 404
    r_other = client.post(
        "/v1/runs/run_other:cancel",
        headers={"Authorization": f"Bearer {token}", "Idempotency-Key": str(uuid4()), "If-Match": '"1"'},
    )
    assert r_other.status_code == 404

    # DEMO write -> 403 READ_ONLY_WORKSPACE
    r_demo = client.post(
        "/v1/runs/run_demo:cancel",
        headers={"Authorization": f"Bearer {token}", "Idempotency-Key": str(uuid4()), "If-Match": '"1"'},
    )
    assert r_demo.status_code == 403
    assert r_demo.json()["error"]["code"] == "READ_ONLY_WORKSPACE"

    # REPLAY while queued -> 409 INVALID_STATE
    r_replay = client.post(
        "/v1/runs/run_replay:cancel",
        headers={"Authorization": f"Bearer {token}", "Idempotency-Key": str(uuid4()), "If-Match": '"1"'},
    )
    assert r_replay.status_code == 409
    assert r_replay.json()["error"]["code"] == "INVALID_STATE"

    # Publication committed first (PUBLISHED) -> new cancel with current version returns 409 INVALID_STATE
    session.runs["run_pub"] = {**session.runs["run_paused"], "id": "run_pub", "status": "PUBLISHED", "version": 6}
    r_pub = client.post(
        "/v1/runs/run_pub:cancel",
        headers={"Authorization": f"Bearer {token}", "Idempotency-Key": str(uuid4()), "If-Match": '"6"'},
    )
    assert r_pub.status_code == 409
    assert r_pub.json()["error"]["code"] == "INVALID_STATE"

    # CANCELLED is not in ACTIVE_STATES, so uq_run_workspace_active is freed
    from bebshax.data.models.runs import ACTIVE_STATES
    assert "CANCELLED" not in ACTIVE_STATES



"""Unit tests for POST /v1/runs/{id}:approve (Ticket 03)."""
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


def _valid_plan() -> dict[str, Any]:
    return {
        "hypotheses": [
            {"id": "h1", "text": "Customers prefer the monthly bundle over single orders."}
        ],
        "questions": [
            {
                "id": "q1",
                "text": "How likely are you to subscribe to the monthly bundle?",
                "paraphrase": "Would you consider signing up for the monthly subscription?",
                "kind": "LIKERT5",
                "hypothesis_id": "h1",
            }
        ],
        "evidence_queries": ["Dhaka subscription delivery willingness to pay"],
        "probes": [{"id": "p1", "hypothesis_id": "h1", "text": "What would make you switch?"}],
        "panel_spec": {"size": 12, "min_personas": 8, "facets": {"region": "Dhaka"}},
        "sensitivity": {"enabled": True, "variants": ["PARAPHRASE"]},
        "estimate": {"calls": 30, "tokens": 75000},
    }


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
    def __init__(self, session: "_ApproveSession", *, nested: bool = False) -> None:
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
    def __init__(self, job_id: UUID, kind: str, payload: dict[str, Any], idempotency_key: str | None, run_id: str | None) -> None:
        self.id = job_id
        self.kind = kind
        self.payload = payload
        self.idempotency_key = idempotency_key
        self.run_id = run_id


class _FakeJobQueue:
    def __init__(self) -> None:
        self.jobs: list[_FakeJob] = []

    async def enqueue(
        self,
        kind: str,
        payload: dict[str, Any] | None = None,
        *,
        max_attempts: int = 3,
        run_after: Any = None,
        idempotency_key: str | None = None,
        run_id: str | None = None,
    ) -> _FakeJob:
        if idempotency_key is not None:
            for existing in self.jobs:
                if existing.idempotency_key == idempotency_key:
                    return existing
        job = _FakeJob(uuid4(), kind, dict(payload or {}), idempotency_key, run_id)
        self.jobs.append(job)
        return job


class _ApproveSession:
    def __init__(self) -> None:
        self._in_tx = False
        now = datetime.now(timezone.utc)
        self.workspaces = {"ws_1": {"id": "ws_1", "owner_user_id": "usr_1", "kind": "PERSONAL"}}
        self.users = {"usr_1": {"id": "usr_1", "firebase_uid": "uid-owner"}}
        self.runs: dict[str, dict[str, Any]] = {
            "run_1": {
                "id": "run_1",
                "workspace_id": "ws_1",
                "study_id": "std_1",
                "pack_id": "ppk_1",
                "study_snapshot": {
                    "study_id": "std_1",
                    "study_version": 1,
                    "title": "Test",
                    "decision_question": "Should we launch?",
                    "context": "",
                    "market": "Bangladesh",
                    "lang": "en",
                    "persona_pack": "bn_in_proxy",
                    "pack_id": "ppk_1",
                    "pack_version": 1,
                    "scenarios": [{"id": "scn_1", "position": 1, "label": "A", "description": "Desc"}],
                    "ready_source_ids": [],
                },
                "mode": "FAKE",
                "status": "AWAITING_APPROVAL",
                "seed": 42,
                "plan": _valid_plan(),
                "plan_version": 1,
                "budget": {"max_usd": 5.0, "max_calls": 220, "max_tokens": 600000},
                "usage": {"calls": 1, "tokens_in": 1000, "tokens_out": 0, "est_cost_usd": 0.0},
                "degraded": False,
                "failure": None,
                "cancel_requested": False,
                "replayed_from_run_id": None,
                "version": 2,
                "event_seq": 4,
                "created_at": now,
                "updated_at": now,
            }
        }
        self.events: list[dict[str, Any]] = [
            {"run_id": "run_1", "workspace_id": "ws_1", "seq": 1, "type": "run.status_changed", "node": None, "payload": {"from": "PLANNING", "to": "AWAITING_APPROVAL"}, "mode": "FAKE", "ts": now, "dedupe_key": "status:PLANNING->AWAITING_APPROVAL"},
            {"run_id": "run_1", "workspace_id": "ws_1", "seq": 2, "type": "node.completed", "node": "guard", "payload": {}, "mode": "FAKE", "ts": now, "dedupe_key": "guard:completed"},
            {"run_id": "run_1", "workspace_id": "ws_1", "seq": 3, "type": "node.completed", "node": "planner", "payload": {}, "mode": "FAKE", "ts": now, "dedupe_key": "planner:v1:completed"},
            {"run_id": "run_1", "workspace_id": "ws_1", "seq": 4, "type": "node.started", "node": "await_approval", "payload": {}, "mode": "FAKE", "ts": now, "dedupe_key": "await_approval:started"},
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
                if "event_seq" in sql and "status" not in sql:
                    row["event_seq"] += 1
                    return _FakeResult([{"event_seq": row["event_seq"]}])
                for field in ("status", "plan", "plan_version"):
                    if field in params:
                        row[field] = params[field]
                if "version" in sql:
                    row["version"] += 1
                row["updated_at"] = datetime.now(timezone.utc)
                return _FakeResult([dict(row)])
            if "UPDATE run_dispatch" in sql:
                rdp_id = next((v for k, v in params.items() if k.startswith("id")), None)
                for d in self.dispatches:
                    if d["id"] == rdp_id:
                        d["job_id"] = params["job_id"]
                        d["dispatched_at"] = params["dispatched_at"]
                        return _FakeResult([d])
                return _FakeResult([])

        if isinstance(stmt, Insert):
            if "INTO run_event" in sql:
                ev = {
                    "workspace_id": params["workspace_id"],
                    "run_id": params["run_id"],
                    "seq": params["seq"],
                    "schema_version": params["schema_version"],
                    "ts": datetime.now(timezone.utc),
                    "mode": params["mode"],
                    "type": params["type"],
                    "node": params.get("node"),
                    "payload": params["payload"],
                    "dedupe_key": params.get("dedupe_key"),
                }
                self.events.append(ev)
                return _FakeResult([ev])
            if "INTO run_dispatch" in sql:
                row = {
                    "id": f"rdp_{len(self.dispatches) + 1}",
                    "workspace_id": params["workspace_id"],
                    "run_id": params["run_id"],
                    "phase": params["phase"],
                    "job_kind": params["job_kind"],
                    "idempotency_key": params["idempotency_key"],
                    "payload": params["payload"],
                    "job_id": None,
                    "dispatched_at": None,
                    "created_at": datetime.now(timezone.utc),
                }
                self.dispatches.append(row)
                return _FakeResult([row])
            if "INTO api_idempotency" in sql:
                row = {
                    "workspace_id": params["workspace_id"],
                    "key": params["key"],
                    "study_id": params["study_id"],
                    "endpoint": params["endpoint"],
                    "request_hash": params["request_hash"],
                    "response_status": params["response_status"],
                    "response_body": params["response_body"],
                    "response_etag": params["response_etag"],
                    "expires_at": params["expires_at"],
                }
                self.idempotency[(params["workspace_id"], params["key"])] = row
                return _FakeResult([row])

        raise AssertionError(f"Unhandled SQL: {sql}")


def _make_client(session: _ApproveSession, queue: _FakeJobQueue) -> TestClient:
    app = create_app()
    app.state.queue = queue
    app.state.token_verifier = FirebaseTokenVerifier(
        _PROJECT_ID,
        transport=httpx.MockTransport(
            lambda request: httpx.Response(200, json={"keys": [_PUBLIC_JWK]})
        ),
    )

    async def _override_db():
        yield session

    app.dependency_overrides[get_db_session] = _override_db
    return TestClient(app)


def test_approve_unchanged_plan_queues_run_and_exact_retry_preserves_etag() -> None:
    session = _ApproveSession()
    queue = _FakeJobQueue()
    client = _make_client(session, queue)
    headers = {
        "Authorization": f"Bearer {_make_token()}",
        "Idempotency-Key": str(uuid4()),
        "If-Match": '"2"',
    }
    body = {"plan": _valid_plan(), "plan_version": 1}

    resp = client.post("/v1/runs/run_1:approve", headers=headers, json=body)
    assert resp.status_code == 202
    assert resp.headers["ETag"] == '"3"'
    data = resp.json()
    assert data["status"] == "QUEUED"
    assert data["plan_version"] == 1
    assert data["version"] == 3
    assert data["last_seq"] == 5
    assert len(queue.jobs) == 1
    assert queue.jobs[0].kind == "run.execute"
    assert queue.jobs[0].run_id == "run_1"

    # Simulate Run advancing in worker after approval
    session.runs["run_1"]["status"] = "RUNNING"
    session.runs["run_1"]["version"] = 4

    retry = client.post("/v1/runs/run_1:approve", headers=headers, json=body)
    assert retry.status_code == 202
    assert retry.headers["ETag"] == '"3"'
    assert retry.json() == data
    assert len(queue.jobs) == 1


def test_approve_edited_plan_increments_plan_version_and_recomputes_estimate() -> None:
    session = _ApproveSession()
    queue = _FakeJobQueue()
    client = _make_client(session, queue)
    edited_plan = _valid_plan()
    edited_plan["panel_spec"]["size"] = 20
    resp = client.post(
        "/v1/runs/run_1:approve",
        headers={
            "Authorization": f"Bearer {_make_token()}",
            "Idempotency-Key": str(uuid4()),
            "If-Match": '"2"',
        },
        json={"plan": edited_plan, "plan_version": 1},
    )
    assert resp.status_code == 202
    data = resp.json()
    assert data["plan_version"] == 2
    assert data["plan"]["panel_spec"]["size"] == 20
    assert data["plan"]["estimate"]["calls"] > 30
    assert queue.jobs[0].payload["plan_edited"] is True
    assert queue.jobs[0].payload["plan_version"] == 2


def test_approve_rejects_stale_versions_invalid_state_invalid_plan_and_key_reuse() -> None:
    session = _ApproveSession()
    queue = _FakeJobQueue()
    client = _make_client(session, queue)
    auth = {"Authorization": f"Bearer {_make_token()}"}

    # Stale If-Match -> 409 VERSION_CONFLICT
    r_stale_etag = client.post(
        "/v1/runs/run_1:approve",
        headers={**auth, "Idempotency-Key": str(uuid4()), "If-Match": '"1"'},
        json={"plan": _valid_plan(), "plan_version": 1},
    )
    assert r_stale_etag.status_code == 409
    assert r_stale_etag.json()["error"]["code"] == "VERSION_CONFLICT"

    # Stale plan_version -> 409 VERSION_CONFLICT
    r_stale_pv = client.post(
        "/v1/runs/run_1:approve",
        headers={**auth, "Idempotency-Key": str(uuid4()), "If-Match": '"2"'},
        json={"plan": _valid_plan(), "plan_version": 2},
    )
    assert r_stale_pv.status_code == 409
    assert r_stale_pv.json()["error"]["code"] == "VERSION_CONFLICT"

    # Invalid plan invariant (min_personas > size) -> 422 VALIDATION_FAILED
    bad_plan = _valid_plan()
    bad_plan["panel_spec"]["min_personas"] = 25
    r_bad_plan = client.post(
        "/v1/runs/run_1:approve",
        headers={**auth, "Idempotency-Key": str(uuid4()), "If-Match": '"2"'},
        json={"plan": bad_plan, "plan_version": 1},
    )
    assert r_bad_plan.status_code == 422
    assert r_bad_plan.json()["error"]["code"] == "VALIDATION_FAILED"

    # Key reuse with different If-Match -> 409 INVALID_STATE (after a valid approval)
    idem_key = str(uuid4())
    r_ok = client.post(
        "/v1/runs/run_1:approve",
        headers={**auth, "Idempotency-Key": idem_key, "If-Match": '"2"'},
        json={"plan": _valid_plan(), "plan_version": 1},
    )
    assert r_ok.status_code == 202
    r_reuse = client.post(
        "/v1/runs/run_1:approve",
        headers={**auth, "Idempotency-Key": idem_key, "If-Match": '"3"'},
        json={"plan": _valid_plan(), "plan_version": 1},
    )
    assert r_reuse.status_code == 409
    assert r_reuse.json()["error"]["code"] == "INVALID_STATE"

    # Non-AWAITING_APPROVAL -> 409 INVALID_STATE
    r_state = client.post(
        "/v1/runs/run_1:approve",
        headers={**auth, "Idempotency-Key": str(uuid4()), "If-Match": '"3"'},
        json={"plan": _valid_plan(), "plan_version": 1},
    )
    assert r_state.status_code == 409
    assert r_state.json()["error"]["code"] == "INVALID_STATE"


def test_approve_enforces_workspace_scope_and_demo_read_only() -> None:
    session = _ApproveSession()
    queue = _FakeJobQueue()
    client = _make_client(session, queue)

    # Cross-workspace -> 404
    r_other = client.post(
        "/v1/runs/run_1:approve",
        headers={
            "Authorization": f"Bearer {_make_token(sub='uid-other', email='other@example.com')}",
            "Idempotency-Key": str(uuid4()),
            "If-Match": '"2"',
        },
        json={"plan": _valid_plan(), "plan_version": 1},
    )
    assert r_other.status_code == 404

    # DEMO workspace -> 403 READ_ONLY_WORKSPACE
    session.workspaces["ws_1"]["kind"] = "DEMO"
    r_demo = client.post(
        "/v1/runs/run_1:approve",
        headers={
            "Authorization": f"Bearer {_make_token()}",
            "Idempotency-Key": str(uuid4()),
            "If-Match": '"2"',
        },
        json={"plan": _valid_plan(), "plan_version": 1},
    )
    assert r_demo.status_code == 403
    assert r_demo.json()["error"]["code"] == "READ_ONLY_WORKSPACE"

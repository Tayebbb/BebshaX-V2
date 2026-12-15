"""Unit tests for Run creation, listing, and snapshot endpoints (Ticket 01)."""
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
from sqlalchemy.sql.dml import Delete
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

    def __iter__(self):
        return iter(self._rows)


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
    def __init__(self, session: "_InMemoryRunSession", *, nested: bool = False) -> None:
        self._session = session
        self._nested = nested

    async def __aenter__(self) -> "_FakeTx":
        if not self._nested:
            self._session._in_tx = True
        return self

    async def __aexit__(self, exc_type, exc, tb) -> None:
        if not self._nested:
            if exc_type is None:
                await self._session.commit()
            else:
                await self._session.rollback()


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


class _InMemoryRunSession:
    """In-memory AsyncSession stub for Run API tests."""

    def __init__(self) -> None:
        self._in_tx = False
        now = datetime.now(timezone.utc)
        self.users: dict[str, dict[str, Any]] = {
            "usr_owner": {"id": "usr_owner", "firebase_uid": "uid-owner"},
            "usr_other": {"id": "usr_other", "firebase_uid": "uid-other"},
        }
        self.workspaces: dict[str, dict[str, Any]] = {
            "ws_own": {"id": "ws_own", "kind": "PERSONAL", "owner_user_id": "usr_owner"},
            "ws_other": {"id": "ws_other", "kind": "PERSONAL", "owner_user_id": "usr_other"},
            "ws_demo": {"id": "ws_demo", "kind": "DEMO", "owner_user_id": None},
        }
        self.studies: list[dict[str, Any]] = [
            {
                "id": "std_01OWN0000000000000000001",
                "workspace_id": "ws_own",
                "title": "Dhaka Meal Kit",
                "decision_question": "Should we launch a weekly meal kit in Dhaka?",
                "context": "Urban working parents",
                "market": {"region": "Dhaka", "age_min": 25, "age_max": 45},
                "lang": "en",
                "persona_pack": "bn_in_proxy",
                "version": 2,
                "created_at": now,
                "updated_at": now,
            },
            {
                "id": "std_01OWN0000000000000000002",
                "workspace_id": "ws_own",
                "title": "Chattogram Tea",
                "decision_question": "Should we launch a cold brew tea line?",
                "context": "Young professionals",
                "market": {"region": "Chattogram"},
                "lang": "en",
                "persona_pack": "bn_in_proxy",
                "version": 1,
                "created_at": now,
                "updated_at": now,
            },
            {
                "id": "std_01OTHER00000000000000001",
                "workspace_id": "ws_other",
                "title": "US Coffee",
                "decision_question": "Should we launch a subscription coffee roast?",
                "context": None,
                "market": {"region": "USA"},
                "lang": "en",
                "persona_pack": "usa",
                "version": 1,
                "created_at": now,
                "updated_at": now,
            },
            {
                "id": "std_01DEMO000000000000000001",
                "workspace_id": "ws_demo",
                "title": "Demo Study",
                "decision_question": "Should we launch a demo product?",
                "context": None,
                "market": {},
                "lang": "en",
                "persona_pack": "usa",
                "version": 1,
                "created_at": now,
                "updated_at": now,
            },
        ]
        self.scenarios: list[dict[str, Any]] = [
            {
                "id": "scn_01",
                "workspace_id": "ws_own",
                "study_id": "std_01OWN0000000000000000001",
                "position": 1,
                "label": "A: Weekly",
                "description": "Weekly delivery box",
                "created_at": now,
            },
            {
                "id": "scn_02",
                "workspace_id": "ws_own",
                "study_id": "std_01OWN0000000000000000001",
                "position": 2,
                "label": "B: On-demand",
                "description": "Pay per order",
                "created_at": now,
            },
        ]
        self.sources: list[dict[str, Any]] = [
            {
                "id": "src_ready_1",
                "workspace_id": "ws_own",
                "study_id": "std_01OWN0000000000000000001",
                "status": "READY",
                "created_at": now,
            },
            {
                "id": "src_pending_1",
                "workspace_id": "ws_own",
                "study_id": "std_01OWN0000000000000000001",
                "status": "PENDING",
                "created_at": now,
            },
        ]
        self.persona_packs: list[dict[str, Any]] = [
            {
                "id": "ppk_01FAKEUSA00000000000000001",
                "slug": "usa",
                "version": 1,
                "dataset_revision": "fake-v1",
                "manifest": {"fixture": True, "mode": "FAKE", "provenance": "SYNTHETIC"},
                "uri": "fixture://persona_pack/usa@1",
                "active": True,
                "created_at": now,
            },
            {
                "id": "ppk_01FAKEBNINPROXY00000000001",
                "slug": "bn_in_proxy",
                "version": 1,
                "dataset_revision": "fake-v1",
                "manifest": {"fixture": True, "mode": "FAKE", "provenance": "SYNTHETIC"},
                "uri": "fixture://persona_pack/bn_in_proxy@1",
                "active": True,
                "created_at": now,
            },
        ]
        self.runs: list[dict[str, Any]] = []
        self.admissions: list[dict[str, Any]] = []
        self.run_events: list[dict[str, Any]] = []
        self.run_dispatches: list[dict[str, Any]] = []
        self.idempotency: list[dict[str, Any]] = []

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
            if "JOIN workspace" in sql and "FROM study" in sql:
                std_id = next((v for k, v in params.items() if k.startswith("id")), None)
                uid = next((v for k, v in params.items() if "firebase_uid" in k), None)
                user = next((u for u in self.users.values() if u["firebase_uid"] == uid), None)
                study = next((s for s in self.studies if s["id"] == std_id), None)
                if study is None:
                    return _FakeResult([])
                ws = self.workspaces[study["workspace_id"]]
                if ws["kind"] == "PERSONAL" and (user is None or ws["owner_user_id"] != user["id"]):
                    return _FakeResult([])
                return _FakeResult([{"workspace_id": ws["id"], "kind": ws["kind"], "user_id": user["id"] if user else None}])
            if "FROM run_admission" in sql:
                user_id = next(v for k, v in params.items() if "user_id" in k)
                cutoff = next(v for k, v in params.items() if "created_at" in k)
                rows = [r for r in self.admissions if r["user_id"] == user_id and r["created_at"] > cutoff]
                return _FakeResult(sorted(rows, key=lambda row: row["created_at"]))
            if "JOIN workspace" in sql and "FROM run" in sql:
                run_id = next((v for k, v in params.items() if k.startswith("id")), None)
                uid = next((v for k, v in params.items() if "firebase_uid" in k), None)
                user = next((u for u in self.users.values() if u["firebase_uid"] == uid), None)
                run = next((r for r in self.runs if r["id"] == run_id), None)
                if run is None:
                    return _FakeResult([])
                ws = self.workspaces[run["workspace_id"]]
                if ws["kind"] == "PERSONAL" and (user is None or ws["owner_user_id"] != user["id"]):
                    return _FakeResult([])
                return _FakeResult([{"workspace_id": ws["id"], "kind": ws["kind"], "user_id": user["id"] if user else None}])
            if "FROM \"user\"" in sql:
                if "FOR UPDATE" in sql:
                    user_id = next((v for k, v in params.items() if k.startswith("id")), None)
                    rows = [u for u in self.users.values() if u["id"] == user_id]
                    return _FakeResult(rows)
                uid = next((v for k, v in params.items() if "firebase_uid" in k), None)
                rows = [u for u in self.users.values() if u["firebase_uid"] == uid]
                return _FakeResult(rows)
            if "FROM workspace" in sql:
                ws_id = next((v for k, v in params.items() if k.startswith("id")), None)
                rows = [w for w in self.workspaces.values() if w["id"] == ws_id]
                return _FakeResult(rows)
            if "FROM study" in sql and "EXISTS" not in sql:
                ws_id = next((v for k, v in params.items() if "workspace_id" in k), None)
                std_id = next((v for k, v in params.items() if k.startswith("id")), None)
                rows = [s for s in self.studies if s["id"] == std_id and (ws_id is None or s["workspace_id"] == ws_id)]
                return _FakeResult(rows)
            if "FROM scenario" in sql:
                ws_id = next((v for k, v in params.items() if "workspace_id" in k), None)
                std_id = next((v for k, v in params.items() if "study_id" in k), None)
                rows = [s for s in self.scenarios if s["workspace_id"] == ws_id and s["study_id"] == std_id]
                return _FakeResult(rows)
            if "FROM source" in sql:
                ws_id = next((v for k, v in params.items() if "workspace_id" in k), None)
                std_id = next((v for k, v in params.items() if "study_id" in k), None)
                rows = [
                    s for s in self.sources
                    if s["workspace_id"] == ws_id and s["study_id"] == std_id and s["status"] == "READY"
                ]
                return _FakeResult(rows)
            if "FROM persona_pack" in sql:
                slug = next((v for k, v in params.items() if "slug" in k), None)
                rows = [p for p in self.persona_packs if p["slug"] == slug and p["active"]]
                return _FakeResult(rows)
            if "FROM api_idempotency" in sql:
                ws_id = next((v for k, v in params.items() if "workspace_id" in k), None)
                key = next((v for k, v in params.items() if "key" in k), None)
                rows = [i for i in self.idempotency if i["workspace_id"] == ws_id and i["key"] == key]
                return _FakeResult(rows)
            if "FROM run_event" in sql:
                ws_id = next((v for k, v in params.items() if "workspace_id" in k), None)
                run_id = next((v for k, v in params.items() if "run_id" in k), None)
                rows = [e for e in self.run_events if e["workspace_id"] == ws_id and e["run_id"] == run_id]
                rows.sort(key=lambda e: e["seq"])
                return _FakeResult(rows)
            if "FROM run" in sql:
                ws_id = next((v for k, v in params.items() if "workspace_id" in k), None)
                std_id = next((v for k, v in params.items() if "study_id" in k), None)
                if std_id is not None:
                    rows = [r for r in self.runs if r["workspace_id"] == ws_id and r["study_id"] == std_id]
                    rows.sort(key=lambda r: (r["created_at"], r["id"]), reverse=True)
                    if "created_at <" in sql:
                        cursor_ts = next((v for k, v in params.items() if "created_at" in k), None)
                        cursor_id = next((v for k, v in params.items() if k.startswith("id")), None)
                        rows = [
                            r for r in rows
                            if (r["created_at"], r["id"]) < (cursor_ts, cursor_id)
                        ]
                    limit_val = next((v for k, v in params.items() if "param_" in k and isinstance(v, int)), None)
                    if limit_val is not None:
                        rows = rows[:limit_val]
                    return _FakeResult(rows)
                run_id = next((v for k, v in params.items() if k.startswith("id")), None)
                if run_id is not None:
                    rows = [r for r in self.runs if r["id"] == run_id and (ws_id is None or r["workspace_id"] == ws_id)]
                    return _FakeResult(rows)
                # Active run check for workspace
                active = {"PLANNING", "AWAITING_APPROVAL", "QUEUED", "RUNNING", "VERIFYING"}
                rows = [r for r in self.runs if r["workspace_id"] == ws_id and r["status"] in active]
                return _FakeResult(rows)

        if isinstance(stmt, Delete) and "DELETE FROM run_admission" in sql:
            return _FakeResult([])

        if isinstance(stmt, Insert):
            now = datetime.now(timezone.utc)
            if "INTO run_admission" in sql:
                self.admissions.append(params)
                return _FakeResult([])
            if "INTO run_event" in sql:
                row = {"ts": now, "schema_version": 1, **params}
                self.run_events.append(row)
                return _FakeResult([row])
            if "INTO run " in sql:
                row = {
                    "id": f"run_01TEST{len(self.runs) + 1:018d}",
                    "workspace_id": params["workspace_id"],
                    "study_id": params["study_id"],
                    "pack_id": params["pack_id"],
                    "study_snapshot": params["study_snapshot"],
                    "mode": params["mode"],
                    "status": params.get("status", "PLANNING"),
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
                    "created_at": now,
                    "updated_at": now,
                }
                self.runs.append(row)
                return _FakeResult([row])
            if "INTO run_dispatch" in sql:
                row = {
                    "id": f"rdp_01TEST{len(self.run_dispatches) + 1:018d}",
                    "workspace_id": params["workspace_id"],
                    "run_id": params["run_id"],
                    "phase": params["phase"],
                    "job_kind": params["job_kind"],
                    "idempotency_key": params["idempotency_key"],
                    "payload": params["payload"],
                    "job_id": None,
                    "dispatched_at": None,
                    "created_at": now,
                }
                self.run_dispatches.append(row)
                return _FakeResult([row])
            if "INTO api_idempotency" in sql:
                self.idempotency = [
                    i for i in self.idempotency
                    if not (i["workspace_id"] == params["workspace_id"] and i["key"] == params["key"])
                ]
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
                    "created_at": now,
                }
                self.idempotency.append(row)
                return _FakeResult([row])

        if isinstance(stmt, Update):
            if "UPDATE run SET event_seq" in sql:
                run_id = next(v for k, v in params.items() if k.startswith("id"))
                run = next(r for r in self.runs if r["id"] == run_id)
                run["event_seq"] += 1
                return _FakeResult([{"event_seq": run["event_seq"]}])
            if "UPDATE run_dispatch" in sql:
                rdp_id = next((v for k, v in params.items() if k.startswith("id")), None)
                for r in self.run_dispatches:
                    if r["id"] == rdp_id:
                        r["job_id"] = params["job_id"]
                        r["dispatched_at"] = params["dispatched_at"]
                        return _FakeResult([r])
                return _FakeResult([])

        raise AssertionError(f"Unexpected SQL: {sql}")


def _make_client(session: _InMemoryRunSession, queue: _FakeJobQueue | None = None) -> TestClient:
    app = create_app()
    app.state.token_verifier = FirebaseTokenVerifier(
        _PROJECT_ID,
        transport=httpx.MockTransport(
            lambda request: httpx.Response(200, json={"keys": [_PUBLIC_JWK]})
        ),
    )
    app.state.queue = queue

    async def _override_session():
        yield session

    app.dependency_overrides[get_db_session] = _override_session
    return TestClient(app)


def test_create_fake_run_captures_immutable_snapshot_and_enqueues_plan() -> None:
    session = _InMemoryRunSession()
    queue = _FakeJobQueue()
    client = _make_client(session, queue)
    headers = {
        "Authorization": f"Bearer {_make_token()}",
        "Idempotency-Key": str(uuid4()),
    }

    resp = client.post(
        "/v1/studies/std_01OWN0000000000000000001/runs",
        headers=headers,
        json={"mode": "FAKE", "seed": 77, "budget": {"max_calls": 150}},
    )
    assert resp.status_code == 202
    assert resp.headers["ETag"] == '"1"'
    body = resp.json()
    assert body["mode"] == "FAKE"
    assert body["status"] == "PLANNING"
    assert body["seed"] == 77
    assert body["plan"] is None
    assert body["plan_version"] == 0
    assert body["last_seq"] == 1
    assert session.run_events[0]["payload"] == {"from": None, "to": "PLANNING"}
    assert body["version"] == 1
    assert body["budget"] == {"max_usd": 5.0, "max_calls": 150, "max_tokens": 600000}
    assert body["node_states"]["guard"] == "PENDING"
    assert body["node_states"]["planner"] == "PENDING"

    # Snapshot & pinned inputs persisted on Run
    saved = session.runs[0]
    assert saved["pack_id"] == "ppk_01FAKEBNINPROXY00000000001"
    snap = saved["study_snapshot"]
    assert snap["version"] == 2
    assert snap["title"] == "Dhaka Meal Kit"
    assert [s["id"] for s in snap["scenarios"]] == ["scn_01", "scn_02"]
    assert snap["ready_source_ids"] == ["src_ready_1"]

    # Outbox + job enqueued
    assert len(session.run_dispatches) == 1
    assert len(queue.jobs) == 1
    assert queue.jobs[0].kind == "run.plan"
    assert queue.jobs[0].run_id == body["id"]

    # Later Study/Source mutations do not affect the Run snapshot
    session.studies[0]["title"] = "Mutated Title"
    session.sources.append({
        "id": "src_ready_2",
        "workspace_id": "ws_own",
        "study_id": "std_01OWN0000000000000000001",
        "status": "READY",
        "created_at": datetime.now(timezone.utc),
    })
    assert session.runs[0]["study_snapshot"]["title"] == "Dhaka Meal Kit"
    assert session.runs[0]["study_snapshot"]["ready_source_ids"] == ["src_ready_1"]


def test_list_study_runs_newest_first_cursor_and_get_run_snapshot() -> None:
    session = _InMemoryRunSession()
    t1 = datetime(2026, 12, 1, 10, 0, tzinfo=timezone.utc)
    t2 = datetime(2026, 12, 1, 11, 0, tzinfo=timezone.utc)
    t3 = datetime(2026, 12, 1, 11, 0, tzinfo=timezone.utc)
    base = {
        "workspace_id": "ws_own",
        "study_id": "std_01OWN0000000000000000001",
        "pack_id": "ppk_01FAKEBNINPROXY00000000001",
        "study_snapshot": {},
        "mode": "FAKE",
        "status": "PUBLISHED",
        "seed": 42,
        "plan": {"hypotheses": []},
        "plan_version": 1,
        "budget": {"max_usd": 5.0, "max_calls": 220, "max_tokens": 600000},
        "usage": {"calls": 3, "tokens_in": 100, "tokens_out": 50, "est_cost_usd": 0.0},
        "degraded": False,
        "failure": None,
        "cancel_requested": False,
        "replayed_from_run_id": None,
        "version": 3,
        "event_seq": 2,
    }
    session.runs.extend([
        {**base, "id": "run_01A", "created_at": t1, "updated_at": t1},
        {**base, "id": "run_01B", "created_at": t2, "updated_at": t2},
        {**base, "id": "run_01C", "created_at": t3, "updated_at": t3},
    ])
    session.run_events.extend([
        {"workspace_id": "ws_own", "run_id": "run_01C", "seq": 1, "node": "guard", "type": "node.completed"},
        {"workspace_id": "ws_own", "run_id": "run_01C", "seq": 2, "node": "planner", "type": "node.started"},
    ])
    client = _make_client(session)
    headers = {"Authorization": f"Bearer {_make_token()}"}

    p1 = client.get("/v1/studies/std_01OWN0000000000000000001/runs?limit=2", headers=headers)
    assert p1.status_code == 200
    assert [i["id"] for i in p1.json()["items"]] == ["run_01C", "run_01B"]
    assert p1.json()["next_cursor"] is not None

    p2 = client.get(
        f"/v1/studies/std_01OWN0000000000000000001/runs?limit=2&cursor={p1.json()['next_cursor']}",
        headers=headers,
    )
    assert p2.status_code == 200
    assert [i["id"] for i in p2.json()["items"]] == ["run_01A"]
    assert p2.json()["next_cursor"] is None

    detail = client.get("/v1/runs/run_01C", headers=headers)
    assert detail.status_code == 200
    assert detail.headers["ETag"] == '"3"'
    body = detail.json()
    assert body["plan"] == {"hypotheses": []}
    assert body["plan_version"] == 1
    assert body["last_seq"] == 2
    assert body["version"] == 3
    assert body["node_states"]["guard"] == "COMPLETED"
    assert body["node_states"]["planner"] == "RUNNING"
    assert body["node_states"]["await_approval"] == "PENDING"


def test_workspace_scoping_demo_write_and_active_run_conflict() -> None:
    session = _InMemoryRunSession()
    queue = _FakeJobQueue()
    client = _make_client(session, queue)
    owner_headers = {"Authorization": f"Bearer {_make_token()}", "Idempotency-Key": str(uuid4())}

    # Cross-workspace 404
    r_cross = client.post(
        "/v1/studies/std_01OTHER00000000000000001/runs",
        headers=owner_headers,
        json={"mode": "FAKE"},
    )
    assert r_cross.status_code == 404

    # DEMO write refusal -> 403 READ_ONLY_WORKSPACE
    r_demo = client.post(
        "/v1/studies/std_01DEMO000000000000000001/runs",
        headers={"Authorization": f"Bearer {_make_token()}", "Idempotency-Key": str(uuid4())},
        json={"mode": "FAKE"},
    )
    assert r_demo.status_code == 403
    assert r_demo.json()["error"]["code"] == "READ_ONLY_WORKSPACE"

    # First Run in ws_own succeeds
    r1 = client.post(
        "/v1/studies/std_01OWN0000000000000000001/runs",
        headers={"Authorization": f"Bearer {_make_token()}", "Idempotency-Key": str(uuid4())},
        json={"mode": "FAKE"},
    )
    assert r1.status_code == 202

    # Second Run on a DIFFERENT Study in ws_own -> 409 ACTIVE_RUN_EXISTS
    r2 = client.post(
        "/v1/studies/std_01OWN0000000000000000002/runs",
        headers={"Authorization": f"Bearer {_make_token()}", "Idempotency-Key": str(uuid4())},
        json={"mode": "FAKE"},
    )
    assert r2.status_code == 409
    assert r2.json()["error"]["code"] == "ACTIVE_RUN_EXISTS"

    # Separate Workspace (ws_other) can start independently
    r_other = client.post(
        "/v1/studies/std_01OTHER00000000000000001/runs",
        headers={
            "Authorization": f"Bearer {_make_token(sub='uid-other', email='other@example.com')}",
            "Idempotency-Key": str(uuid4()),
        },
        json={"mode": "FAKE"},
    )
    assert r_other.status_code == 202

    # Cross-workspace GET /v1/runs/{id} -> 404
    other_run_id = r_other.json()["id"]
    assert client.get(f"/v1/runs/{other_run_id}", headers={"Authorization": f"Bearer {_make_token()}"}).status_code == 404


def test_idempotency_replay_after_advance_conflict_expiry_and_no_store_on_rejection() -> None:
    session = _InMemoryRunSession()
    queue = _FakeJobQueue()
    client = _make_client(session, queue)

    # Missing or invalid Idempotency-Key -> 422
    r_missing = client.post(
        "/v1/studies/std_01OWN0000000000000000001/runs",
        headers={"Authorization": f"Bearer {_make_token()}"},
        json={"mode": "FAKE"},
    )
    assert r_missing.status_code == 422

    # Rejected request (mode LIVE unavailable -> 503) consumes no stored idempotency entry
    key_rejected = str(uuid4())
    r_503 = client.post(
        "/v1/studies/std_01OWN0000000000000000001/runs",
        headers={"Authorization": f"Bearer {_make_token()}", "Idempotency-Key": key_rejected},
        json={"mode": "LIVE"},
    )
    assert r_503.status_code == 503
    assert len(session.idempotency) == 0

    # Same key can now be used for a valid FAKE request
    r1 = client.post(
        "/v1/studies/std_01OWN0000000000000000001/runs",
        headers={"Authorization": f"Bearer {_make_token()}", "Idempotency-Key": key_rejected},
        json={"mode": "FAKE", "seed": 11},
    )
    assert r1.status_code == 202
    assert r1.headers["ETag"] == '"1"'
    original_body = r1.json()

    # Advance Run state & version; exact retry still returns original 202, body, and ETag '"1"'
    session.runs[0]["status"] = "PUBLISHED"
    session.runs[0]["version"] = 5
    r_retry = client.post(
        "/v1/studies/std_01OWN0000000000000000001/runs",
        headers={"Authorization": f"Bearer {_make_token()}", "Idempotency-Key": key_rejected},
        json={"mode": "FAKE", "seed": 11},
    )
    assert r_retry.status_code == 202
    assert r_retry.headers["ETag"] == '"1"'
    assert r_retry.json() == original_body
    assert len(queue.jobs) == 1

    # Conflicting reuse (different seed or different study) -> 409 INVALID_STATE
    r_conflict_seed = client.post(
        "/v1/studies/std_01OWN0000000000000000001/runs",
        headers={"Authorization": f"Bearer {_make_token()}", "Idempotency-Key": key_rejected},
        json={"mode": "FAKE", "seed": 99},
    )
    assert r_conflict_seed.status_code == 409
    assert r_conflict_seed.json()["error"]["code"] == "INVALID_STATE"

    r_conflict_study = client.post(
        "/v1/studies/std_01OWN0000000000000000002/runs",
        headers={"Authorization": f"Bearer {_make_token()}", "Idempotency-Key": key_rejected},
        json={"mode": "FAKE", "seed": 11},
    )
    assert r_conflict_study.status_code == 409
    assert r_conflict_study.json()["error"]["code"] == "INVALID_STATE"

    # Expired key can be reused
    session.idempotency[0]["expires_at"] = datetime(2020, 1, 1, tzinfo=timezone.utc)
    r_reused = client.post(
        "/v1/studies/std_01OWN0000000000000000002/runs",
        headers={"Authorization": f"Bearer {_make_token()}", "Idempotency-Key": key_rejected},
        json={"mode": "FAKE", "seed": 22},
    )
    assert r_reused.status_code == 202
    assert r_reused.json()["study_id"] == "std_01OWN0000000000000000002"


def test_default_live_mode_missing_pack_503_and_policy_refused_422() -> None:
    session = _InMemoryRunSession()
    queue = _FakeJobQueue()
    client = _make_client(session, queue)

    # Omitted mode defaults to LIVE -> 503 UNAVAILABLE without creating a Run
    r_live = client.post(
        "/v1/studies/std_01OWN0000000000000000001/runs",
        headers={"Authorization": f"Bearer {_make_token()}", "Idempotency-Key": str(uuid4())},
        json={},
    )
    assert r_live.status_code == 503
    assert r_live.json()["error"]["code"] == "UNAVAILABLE"
    assert len(session.runs) == 0

    # Deterministic policy refusal -> 422 POLICY_REFUSED without creating a Run
    session.studies[0]["decision_question"] = "Should we test clinical efficacy to cure diabetes?"
    r_policy = client.post(
        "/v1/studies/std_01OWN0000000000000000001/runs",
        headers={"Authorization": f"Bearer {_make_token()}", "Idempotency-Key": str(uuid4())},
        json={"mode": "FAKE"},
    )
    assert r_policy.status_code == 422
    assert r_policy.json()["error"]["code"] == "POLICY_REFUSED"
    assert len(session.runs) == 0

    # Missing fixture pack -> 503 UNAVAILABLE without creating a Run
    session.studies[0]["decision_question"] = "Should we launch a weekly meal kit in Dhaka?"
    session.persona_packs.clear()
    r_no_pack = client.post(
        "/v1/studies/std_01OWN0000000000000000001/runs",
        headers={"Authorization": f"Bearer {_make_token()}", "Idempotency-Key": str(uuid4())},
        json={"mode": "FAKE"},
    )
    assert r_no_pack.status_code == 503
    assert r_no_pack.json()["error"]["code"] == "UNAVAILABLE"
    assert len(session.runs) == 0

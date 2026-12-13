"""Unit tests for POST /v1/studies/{id}/sources URL intake and durable handoff."""
from __future__ import annotations

from datetime import datetime, timezone
import json
import time
from typing import Any

from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient
import httpx
import jwt
from jwt.algorithms import RSAAlgorithm
from sqlalchemy.sql.dml import Insert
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


class _FakeResult:
    def __init__(self, rows: list[dict[str, Any]]) -> None:
        self._rows = rows

    def mappings(self) -> _FakeMappings:
        return _FakeMappings(self._rows)


class _FakeTx:
    def __init__(self, session: "_InMemorySession", *, nested: bool = False) -> None:
        self._session = session
        self._nested = nested
        self._savepoint: tuple[list[dict[str, Any]], list[dict[str, Any]]] | None = None

    async def __aenter__(self) -> "_FakeTx":
        self._savepoint = (
            list(self._session.sources),
            list(self._session.ingestion_requests),
        )
        if not self._nested:
            self._session._in_tx = True
        return self

    async def __aexit__(self, exc_type, exc, tb) -> None:
        if exc_type is not None and self._savepoint is not None:
            self._session.sources, self._session.ingestion_requests = self._savepoint
        self._savepoint = None
        if not self._nested:
            self._session._in_tx = False


class _InMemorySession:
    def __init__(self, *, fail_on_request_insert: bool = False) -> None:
        self._in_tx = False
        self._snapshot: tuple[list[dict[str, Any]], list[dict[str, Any]]] | None = None
        self._fail_on_request_insert = fail_on_request_insert
        self._seq = 0
        now = datetime(2026, 12, 11, 9, 0, 0, tzinfo=timezone.utc)
        self.users = {
            "usr_owner": {"id": "usr_owner", "firebase_uid": "uid-owner"},
            "usr_other": {"id": "usr_other", "firebase_uid": "uid-other"},
        }
        self.workspaces = {
            "ws_own": {"id": "ws_own", "kind": "PERSONAL", "owner_user_id": "usr_owner"},
            "ws_other": {"id": "ws_other", "kind": "PERSONAL", "owner_user_id": "usr_other"},
            "ws_demo": {"id": "ws_demo", "kind": "DEMO", "owner_user_id": None},
        }
        self.studies = [
            {"id": "std_own_1", "workspace_id": "ws_own", "created_at": now},
            {"id": "std_other_1", "workspace_id": "ws_other", "created_at": now},
            {"id": "std_demo_1", "workspace_id": "ws_demo", "created_at": now},
        ]
        self.runs: list[dict[str, Any]] = []
        self.sources: list[dict[str, Any]] = []
        self.ingestion_requests: list[dict[str, Any]] = []

    def in_transaction(self) -> bool:
        return self._in_tx

    def begin(self) -> _FakeTx:
        return _FakeTx(self, nested=False)

    def begin_nested(self) -> _FakeTx:
        return _FakeTx(self, nested=True)

    async def commit(self) -> None:
        self._snapshot = None
        self._in_tx = False

    async def execute(self, stmt: Any) -> _FakeResult:
        self._in_tx = True
        if isinstance(stmt, Select):
            return self._exec_select(stmt)
        if isinstance(stmt, Insert):
            return self._exec_insert(stmt)
        raise NotImplementedError(f"Unsupported statement: {type(stmt)}")

    def _access_for_ws(self, ws_id: str, uid: str | None) -> list[dict[str, Any]]:
        ws = self.workspaces.get(ws_id)
        if ws is None:
            return []
        user = next((u for u in self.users.values() if u["firebase_uid"] == uid), None)
        if ws["kind"] == "DEMO":
            return [{"workspace_id": ws["id"], "kind": "DEMO", "user_id": user["id"] if user else None}]
        if user is not None and ws["owner_user_id"] == user["id"]:
            return [{"workspace_id": ws["id"], "kind": "PERSONAL", "user_id": user["id"]}]
        return []

    def _exec_select(self, stmt: Select) -> _FakeResult:
        params = stmt.compile().params
        sql = str(stmt)
        if "FROM study JOIN workspace" in sql:
            study_id = params.get("id_1")
            uid = params.get("firebase_uid_1")
            study = next((s for s in self.studies if s["id"] == study_id), None)
            if study is None:
                return _FakeResult([])
            return _FakeResult(self._access_for_ws(study["workspace_id"], uid))
        if "FROM study " in sql:
            ws_id = params.get("workspace_id_1")
            study_id = params.get("id_1")
            row = next(
                (s for s in self.studies if s["workspace_id"] == ws_id and s["id"] == study_id),
                None,
            )
            return _FakeResult([row] if row else [])
        raise NotImplementedError(f"Unsupported select: {sql}")

    def _exec_insert(self, stmt: Insert) -> _FakeResult:
        params = stmt.compile().params
        table_name = stmt.table.name
        self._seq += 1
        now = datetime(2026, 12, 11, 9, 5, self._seq % 60, tzinfo=timezone.utc)
        if table_name == "source":
            row = {
                "id": f"src_{self._seq:026d}",
                "workspace_id": params["workspace_id"],
                "study_id": params["study_id"],
                "kind": params["kind"],
                "uri": params.get("uri"),
                "title": params["title"],
                "content_hash": params.get("content_hash"),
                "status": params.get("status", "PENDING"),
                "bytes": params.get("bytes"),
                "error_message": params.get("error_message"),
                "fetched_at": params.get("fetched_at"),
                "created_at": now,
            }
            self.sources.append(row)
            return _FakeResult([row])
        if table_name == "source_ingestion_request":
            if self._fail_on_request_insert:
                raise RuntimeError("Simulated DB failure on ingestion request insert")
            row = {
                "id": f"sir_{self._seq:026d}",
                "workspace_id": params["workspace_id"],
                "source_id": params["source_id"],
                "job_kind": params.get("job_kind", "source.ingest"),
                "idempotency_key": params["idempotency_key"],
                "status": params.get("status", "PENDING"),
                "payload": params.get("payload", {}),
                "created_at": now,
                "updated_at": now,
            }
            self.ingestion_requests.append(row)
            return _FakeResult([row])
        raise NotImplementedError(f"Unsupported insert: {table_name}")


def _build_client(session: _InMemorySession, *, raise_server_exceptions: bool = True) -> TestClient:
    app = create_app()
    app.state.token_verifier = FirebaseTokenVerifier(
        _PROJECT_ID,
        transport=httpx.MockTransport(
            lambda request: httpx.Response(
                200,
                json={"keys": [_PUBLIC_JWK]},
                headers={"Cache-Control": "public, max-age=3600"},
            )
        ),
    )

    async def _override_db():
        yield session

    app.dependency_overrides[get_db_session] = _override_db
    return TestClient(app, raise_server_exceptions=raise_server_exceptions)


def test_create_url_source_access_and_disabled_gate(monkeypatch) -> None:
    monkeypatch.delenv("SOURCE_INGESTION_ENABLED", raising=False)
    session = _InMemorySession()
    client = _build_client(session)
    owner_headers = {"Authorization": f"Bearer {_make_token()}"}

    unauth = client.post("/v1/studies/std_own_1/sources", json={"kind": "URL", "uri": "https://example.com"})
    assert unauth.status_code == 401

    demo_invalid = client.post(
        "/v1/studies/std_demo_1/sources",
        headers=owner_headers,
        json={"kind": "URL", "uri": "ftp://invalid.example.com"},
    )
    assert demo_invalid.status_code == 403
    assert demo_invalid.json()["error"]["code"] == "READ_ONLY_WORKSPACE"

    missing = client.post(
        "/v1/studies/std_missing/sources",
        headers=owner_headers,
        json={"kind": "URL", "uri": "ftp://invalid.example.com"},
    )
    foreign = client.post(
        "/v1/studies/std_other_1/sources",
        headers=owner_headers,
        json={"kind": "URL", "uri": "ftp://invalid.example.com"},
    )
    assert missing.status_code == 404
    assert foreign.status_code == 404
    assert missing.json()["error"]["code"] == foreign.json()["error"]["code"] == "NOT_FOUND"
    assert missing.json()["error"]["message"] == foreign.json()["error"]["message"]

    disabled = client.post(
        "/v1/studies/std_own_1/sources",
        headers=owner_headers,
        json={"kind": "URL", "uri": "https://example.com/report"},
    )
    assert disabled.status_code == 503
    assert disabled.json()["error"]["code"] == "UNAVAILABLE"
    assert session.sources == []
    assert session.ingestion_requests == []


def test_create_url_source_enabled_persists_source_and_request_including_active_run(monkeypatch) -> None:
    monkeypatch.setenv("SOURCE_INGESTION_ENABLED", "true")
    session = _InMemorySession()
    session.runs.append(
        {
            "id": "run_active_1",
            "workspace_id": "ws_own",
            "study_id": "std_own_1",
            "status": "RUNNING",
        }
    )
    client = _build_client(session)
    owner_headers = {"Authorization": f"Bearer {_make_token()}"}

    resp = client.post(
        "/v1/studies/std_own_1/sources",
        headers=owner_headers,
        json={
            "id": "src_client_supplied",
            "kind": "URL",
            "uri": "https://example.com/reports/dhaka-2026",
            "title": "  <b>Dhaka</b> <i>বাজার</i> Report  ",
        },
    )
    assert resp.status_code == 202
    body = resp.json()
    assert body["id"] != "src_client_supplied"
    assert body["id"].startswith("src_")
    assert body["study_id"] == "std_own_1"
    assert body["workspace_id"] == "ws_own"
    assert body["kind"] == "URL"
    assert body["uri"] == "https://example.com/reports/dhaka-2026"
    assert body["title"] == "Dhaka বাজার Report"
    assert body["status"] == "PENDING"
    assert body["content_hash"] is None
    assert body["bytes"] is None
    assert body["error_message"] is None
    assert body["fetched_at"] is None

    assert len(session.sources) == 1
    assert len(session.ingestion_requests) == 1
    req = session.ingestion_requests[0]
    assert req["workspace_id"] == "ws_own"
    assert req["source_id"] == body["id"]
    assert req["job_kind"] == "source.ingest"
    assert req["idempotency_key"] == f"source-ingest:{body['id']}"
    assert req["status"] == "PENDING"
    assert req["payload"]["source_id"] == body["id"]
    assert req["payload"]["uri"] == "https://example.com/reports/dhaka-2026"

    fallback_resp = client.post(
        "/v1/studies/std_own_1/sources",
        headers=owner_headers,
        json={"kind": "URL", "uri": "https://news.example.org/2026/market?q=1"},
    )
    assert fallback_resp.status_code == 202
    fallback_body = fallback_resp.json()
    assert fallback_body["title"] == "news.example.org/2026/market"
    assert len(session.sources) == 2
    assert len(session.ingestion_requests) == 2


def test_create_url_source_rollback_leaves_neither_record(monkeypatch) -> None:
    monkeypatch.setenv("SOURCE_INGESTION_ENABLED", "true")
    session = _InMemorySession(fail_on_request_insert=True)
    client = _build_client(session, raise_server_exceptions=False)
    owner_headers = {"Authorization": f"Bearer {_make_token()}"}

    resp = client.post(
        "/v1/studies/std_own_1/sources",
        headers=owner_headers,
        json={"kind": "URL", "uri": "https://example.com/will-fail"},
    )
    assert resp.status_code == 500
    assert session.sources == []
    assert session.ingestion_requests == []


def test_source_ingestion_request_cascade_and_repo_registration() -> None:
    from bebshax.data.models.sources import SourceIngestionRequest
    from bebshax.data.repository import _TABLES

    assert SourceIngestionRequest in _TABLES
    fks = list(SourceIngestionRequest.__table__.foreign_keys)
    assert len(fks) == 2
    assert all(fk.ondelete == "CASCADE" for fk in fks)
    assert {fk.column.table.name for fk in fks} == {"source"}


def test_create_url_source_validation_errors(monkeypatch) -> None:
    monkeypatch.delenv("SOURCE_INGESTION_ENABLED", raising=False)
    session = _InMemorySession()
    client = _build_client(session)
    owner_headers = {"Authorization": f"Bearer {_make_token()}"}

    bad_json = client.post(
        "/v1/studies/std_own_1/sources",
        headers={**owner_headers, "Content-Type": "application/json"},
        content="{not json",
    )
    assert bad_json.status_code == 422
    assert bad_json.json()["error"]["code"] == "VALIDATION_FAILED"

    cases = [
        {"kind": "FILE", "uri": "https://example.com"},
        {"kind": "URL", "uri": "ftp://example.com/file"},
        {"kind": "URL", "uri": "javascript:alert(1)"},
        {"kind": "URL", "uri": "https://"},
        {"kind": "URL", "uri": "https://example.com/has space"},
        {"kind": "URL", "uri": "https://example.com", "title": "<b>   </b>"},
        {"kind": "URL", "uri": "https://example.com", "extra_field": "nope"},
    ]
    for payload in cases:
        resp = client.post("/v1/studies/std_own_1/sources", headers=owner_headers, json=payload)
        assert resp.status_code == 422, f"Expected 422 for {payload}, got {resp.status_code}"
        assert resp.json()["error"]["code"] == "VALIDATION_FAILED"
    assert session.sources == []
    assert session.ingestion_requests == []


def test_create_url_source_enabled_persists_source_and_request_including_active_run(monkeypatch) -> None:
    monkeypatch.setenv("SOURCE_INGESTION_ENABLED", "true")
    session = _InMemorySession()
    session.runs.append(
        {
            "id": "run_active_1",
            "workspace_id": "ws_own",
            "study_id": "std_own_1",
            "status": "RUNNING",
        }
    )
    client = _build_client(session)
    owner_headers = {"Authorization": f"Bearer {_make_token()}"}

    resp = client.post(
        "/v1/studies/std_own_1/sources",
        headers=owner_headers,
        json={
            "id": "src_client_supplied",
            "kind": "URL",
            "uri": "https://example.com/reports/dhaka-2026",
            "title": "  <b>Dhaka</b> <i>বাজার</i> Report  ",
        },
    )
    assert resp.status_code == 202
    body = resp.json()
    assert body["id"] != "src_client_supplied"
    assert body["id"].startswith("src_")
    assert body["study_id"] == "std_own_1"
    assert body["workspace_id"] == "ws_own"
    assert body["kind"] == "URL"
    assert body["uri"] == "https://example.com/reports/dhaka-2026"
    assert body["title"] == "Dhaka বাজার Report"
    assert body["status"] == "PENDING"
    assert body["content_hash"] is None
    assert body["bytes"] is None
    assert body["error_message"] is None
    assert body["fetched_at"] is None

    assert len(session.sources) == 1
    assert len(session.ingestion_requests) == 1
    req = session.ingestion_requests[0]
    assert req["workspace_id"] == "ws_own"
    assert req["source_id"] == body["id"]
    assert req["job_kind"] == "source.ingest"
    assert req["idempotency_key"] == f"source-ingest:{body['id']}"
    assert req["status"] == "PENDING"
    assert req["payload"]["source_id"] == body["id"]
    assert req["payload"]["uri"] == "https://example.com/reports/dhaka-2026"

    fallback_resp = client.post(
        "/v1/studies/std_own_1/sources",
        headers=owner_headers,
        json={"kind": "URL", "uri": "https://news.example.org/2026/market?q=1"},
    )
    assert fallback_resp.status_code == 202
    fallback_body = fallback_resp.json()
    assert fallback_body["title"] == "news.example.org/2026/market"
    assert len(session.sources) == 2
    assert len(session.ingestion_requests) == 2


def test_create_url_source_rollback_leaves_neither_record(monkeypatch) -> None:
    monkeypatch.setenv("SOURCE_INGESTION_ENABLED", "true")
    session = _InMemorySession(fail_on_request_insert=True)
    client = _build_client(session, raise_server_exceptions=False)
    owner_headers = {"Authorization": f"Bearer {_make_token()}"}

    resp = client.post(
        "/v1/studies/std_own_1/sources",
        headers=owner_headers,
        json={"kind": "URL", "uri": "https://example.com/will-fail"},
    )
    assert resp.status_code == 500
    assert session.sources == []
    assert session.ingestion_requests == []


def test_source_ingestion_request_cascade_and_repo_registration() -> None:
    from bebshax.data.models.sources import SourceIngestionRequest
    from bebshax.data.repository import _TABLES

    assert SourceIngestionRequest in _TABLES
    fks = list(SourceIngestionRequest.__table__.foreign_keys)
    assert len(fks) == 2
    assert all(fk.ondelete == "CASCADE" for fk in fks)
    assert {fk.column.table.name for fk in fks} == {"source"}

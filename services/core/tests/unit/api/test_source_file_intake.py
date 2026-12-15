"""Unit tests for POST /v1/studies/{id}/sources multipart file upload & durable staging."""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
import time
from typing import Any

from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient
import httpx
import jwt
from jwt.algorithms import RSAAlgorithm
import pytest
from sqlalchemy.exc import IntegrityError
from sqlalchemy.sql.dml import Delete, Insert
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


class _FakeDiag:
    def __init__(self, constraint_name: str) -> None:
        self.constraint_name = constraint_name


class _FakeUniqueViolation(Exception):
    def __init__(self, constraint_name: str) -> None:
        super().__init__(f'duplicate key value violates unique constraint "{constraint_name}"')
        self.diag = _FakeDiag(constraint_name)


class _FakeMappings:
    def __init__(self, rows: list[dict[str, Any]]) -> None:
        self._rows = rows

    def one(self) -> dict[str, Any]:
        assert len(self._rows) == 1
        return self._rows[0]

    def one_or_none(self) -> dict[str, Any] | None:
        return self._rows[0] if self._rows else None


class _FakeResult:
    def __init__(self, rows: list[dict[str, Any]], *, scalar: Any = None) -> None:
        self._rows = rows
        self._scalar = scalar

    def mappings(self) -> _FakeMappings:
        return _FakeMappings(self._rows)

    def scalar_one_or_none(self) -> Any:
        return self._scalar


class _FakeTx:
    def __init__(self, session: "_InMemorySession", *, nested: bool = False) -> None:
        self._session = session
        self._nested = nested
        self._savepoint: tuple[
            list[dict[str, Any]],
            list[dict[str, Any]],
            list[dict[str, Any]],
        ] | None = None

    async def __aenter__(self) -> "_FakeTx":
        self._savepoint = (
            list(self._session.sources),
            list(self._session.staged_uploads),
            list(self._session.ingestion_requests),
        )
        if not self._nested:
            self._session._in_tx = True
        return self

    async def __aexit__(self, exc_type, exc, tb) -> None:
        if exc_type is not None and self._savepoint is not None:
            (
                self._session.sources,
                self._session.staged_uploads,
                self._session.ingestion_requests,
            ) = self._savepoint
        self._savepoint = None
        if not self._nested:
            self._session._in_tx = False


class _InMemorySession:
    def __init__(
        self,
        *,
        fail_on_staging_insert: bool = False,
        fail_on_request_insert: bool = False,
    ) -> None:
        self._in_tx = False
        self._fail_on_staging_insert = fail_on_staging_insert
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
            {"id": "std_own_2", "workspace_id": "ws_own", "created_at": now},
            {"id": "std_other_1", "workspace_id": "ws_other", "created_at": now},
            {"id": "std_demo_1", "workspace_id": "ws_demo", "created_at": now},
        ]
        self.runs: list[dict[str, Any]] = []
        self.sources: list[dict[str, Any]] = []
        self.staged_uploads: list[dict[str, Any]] = []
        self.ingestion_requests: list[dict[str, Any]] = []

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
        self._in_tx = True
        if isinstance(stmt, Select):
            return self._exec_select(stmt)
        if isinstance(stmt, Insert):
            return self._exec_insert(stmt)
        if isinstance(stmt, Delete):
            return self._exec_delete(stmt)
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
        if "FROM source JOIN workspace" in sql:
            source_id = params.get("id_1")
            uid = params.get("firebase_uid_1")
            source = next((s for s in self.sources if s["id"] == source_id), None)
            if source is None:
                return _FakeResult([])
            return _FakeResult(self._access_for_ws(source["workspace_id"], uid))
        if "FROM study " in sql:
            ws_id = params.get("workspace_id_1")
            study_id = params.get("id_1")
            if "active_run_id" in sql:
                return _FakeResult([{"has_runs": False, "active_run_id": None}])
            row = next(
                (s for s in self.studies if s["workspace_id"] == ws_id and s["id"] == study_id),
                None,
            )
            return _FakeResult([row] if row else [])
        if "FROM source " in sql:
            ws_id = params.get("workspace_id_1")
            source_id = params.get("id_1")
            row = next(
                (s for s in self.sources if s["workspace_id"] == ws_id and s["id"] == source_id),
                None,
            )
            return _FakeResult([row] if row else [])
        if "FROM run " in sql:
            return _FakeResult([{"total": 0, "active_run_id": None}])
        raise NotImplementedError(f"Unsupported select: {sql}")

    def _exec_insert(self, stmt: Insert) -> _FakeResult:
        params = stmt.compile().params
        table_name = stmt.table.name
        self._seq += 1
        now = datetime(2026, 12, 11, 9, 5, self._seq % 60, tzinfo=timezone.utc)
        if table_name == "source":
            content_hash = params.get("content_hash")
            study_id = params["study_id"]
            if content_hash is not None and any(
                s["study_id"] == study_id and s.get("content_hash") == content_hash
                for s in self.sources
            ):
                raise IntegrityError(
                    "INSERT INTO source ...",
                    params,
                    _FakeUniqueViolation("uq_source_study_id_content_hash"),
                )
            row = {
                "id": f"src_{self._seq:026d}",
                "workspace_id": params["workspace_id"],
                "study_id": study_id,
                "kind": params["kind"],
                "uri": params.get("uri"),
                "title": params["title"],
                "content_hash": content_hash,
                "status": params.get("status", "PENDING"),
                "bytes": params.get("bytes"),
                "error_message": params.get("error_message"),
                "fetched_at": params.get("fetched_at"),
                "created_at": now,
            }
            self.sources.append(row)
            return _FakeResult([row])
        if table_name == "source_staged_upload":
            if self._fail_on_staging_insert:
                raise RuntimeError("Simulated DB failure on staged upload insert")
            row = {
                "id": f"ssu_{self._seq:026d}",
                "workspace_id": params["workspace_id"],
                "source_id": params["source_id"],
                "content_type": params["content_type"],
                "content": params["content"],
                "created_at": now,
            }
            self.staged_uploads.append(row)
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

    def _exec_delete(self, stmt: Delete) -> _FakeResult:
        params = stmt.compile().params
        table_name = stmt.table.name
        if table_name == "source":
            ws_id = params.get("workspace_id_1")
            source_id = params.get("id_1")
            before = len(self.sources)
            self.sources = [
                s for s in self.sources
                if not (s["workspace_id"] == ws_id and s["id"] == source_id)
            ]
            if len(self.sources) < before:
                self.staged_uploads = [
                    u for u in self.staged_uploads
                    if not (u["workspace_id"] == ws_id and u["source_id"] == source_id)
                ]
                self.ingestion_requests = [
                    r for r in self.ingestion_requests
                    if not (r["workspace_id"] == ws_id and r["source_id"] == source_id)
                ]
                return _FakeResult([], scalar=ws_id)
            return _FakeResult([], scalar=None)
        raise NotImplementedError(f"Unsupported delete: {table_name}")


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
        try:
            yield session
        finally:
            if session.in_transaction():
                await session.rollback()

    app.dependency_overrides[get_db_session] = _override_db
    return TestClient(app, raise_server_exceptions=raise_server_exceptions)


@pytest.mark.parametrize(
    ("filename", "media_type", "payload"),
    [
        ("report.pdf", "application/pdf", b"%PDF-1.4\nfake pdf bytes"),
        ("notes.txt", "text/plain", b"Plain text market notes."),
        ("summary.md", "text/markdown", b"# Summary\nMarkdown evidence."),
    ],
)
def test_upload_supported_files_persists_source_staging_and_request(
    monkeypatch,
    filename: str,
    media_type: str,
    payload: bytes,
) -> None:
    monkeypatch.setenv("SOURCE_INGESTION_ENABLED", "true")
    session = _InMemorySession()
    client = _build_client(session)
    owner_headers = {"Authorization": f"Bearer {_make_token()}"}

    resp = client.post(
        "/v1/studies/std_own_1/sources",
        headers=owner_headers,
        files={"file": (filename, payload, media_type)},
    )

    assert resp.status_code == 202
    body = resp.json()
    expected_hash = f"sha256:{hashlib.sha256(payload).hexdigest()}"
    assert body["kind"] == "FILE"
    assert body["uri"] is None
    assert body["title"] == filename
    assert body["status"] == "PENDING"
    assert body["bytes"] == len(payload)
    assert body["content_hash"] == expected_hash
    assert body["study_id"] == "std_own_1"
    assert body["workspace_id"] == "ws_own"

    assert len(session.sources) == 1
    assert len(session.staged_uploads) == 1
    staged = session.staged_uploads[0]
    assert staged["source_id"] == body["id"]
    assert staged["workspace_id"] == "ws_own"
    assert staged["content"] == payload
    assert staged["content_type"] == media_type

    assert len(session.ingestion_requests) == 1
    req = session.ingestion_requests[0]
    assert req["source_id"] == body["id"]
    assert req["job_kind"] == "source.ingest"
    assert req["idempotency_key"] == f"source-ingest:{body['id']}"
    assert req["status"] == "PENDING"
    assert not session.in_transaction()


def test_file_upload_access_and_activation_gates(monkeypatch) -> None:
    monkeypatch.delenv("SOURCE_INGESTION_ENABLED", raising=False)
    session = _InMemorySession()
    client = _build_client(session)
    owner_headers = {"Authorization": f"Bearer {_make_token()}"}

    unauth = client.post(
        "/v1/studies/std_own_1/sources",
        files={"file": ("notes.txt", b"hello", "text/plain")},
    )
    assert unauth.status_code == 401
    assert unauth.json()["error"]["code"] == "UNAUTHENTICATED"

    # DEMO 403 must happen before validation / size checks and before 503 activation gate
    demo = client.post(
        "/v1/studies/std_demo_1/sources",
        headers=owner_headers,
        files={"file": ("bad.exe", b"x" * 100, "application/octet-stream")},
    )
    assert demo.status_code == 403
    assert demo.json()["error"]["code"] == "READ_ONLY_WORKSPACE"

    missing = client.post(
        "/v1/studies/std_missing/sources",
        headers=owner_headers,
        files={"file": ("notes.txt", b"hello", "text/plain")},
    )
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "NOT_FOUND"

    foreign = client.post(
        "/v1/studies/std_other_1/sources",
        headers=owner_headers,
        files={"file": ("notes.txt", b"hello", "text/plain")},
    )
    assert foreign.status_code == 404
    assert foreign.json()["error"]["code"] == "NOT_FOUND"

    disabled = client.post(
        "/v1/studies/std_own_1/sources",
        headers=owner_headers,
        files={"file": ("notes.txt", b"hello", "text/plain")},
    )
    assert disabled.status_code == 503
    assert disabled.json()["error"]["code"] == "UNAVAILABLE"
    assert session.sources == []
    assert session.staged_uploads == []
    assert session.ingestion_requests == []


def test_file_upload_10_mib_boundary(monkeypatch) -> None:
    monkeypatch.setenv("SOURCE_INGESTION_ENABLED", "true")
    session = _InMemorySession()
    client = _build_client(session)
    owner_headers = {"Authorization": f"Bearer {_make_token()}"}

    exact_limit = b"a" * (10 * 1024 * 1024)
    ok_resp = client.post(
        "/v1/studies/std_own_1/sources",
        headers=owner_headers,
        files={"file": ("exact.txt", exact_limit, "text/plain")},
    )
    assert ok_resp.status_code == 202
    assert ok_resp.json()["bytes"] == 10 * 1024 * 1024
    assert len(session.staged_uploads) == 1
    assert len(session.staged_uploads[0]["content"]) == 10 * 1024 * 1024

    over_limit = b"b" * (10 * 1024 * 1024 + 1)
    too_large = client.post(
        "/v1/studies/std_own_1/sources",
        headers=owner_headers,
        files={"file": ("oversized.txt", over_limit, "text/plain")},
    )
    assert too_large.status_code == 413
    assert too_large.json()["error"]["code"] == "PAYLOAD_TOO_LARGE"
    assert len(session.sources) == 1
    assert len(session.staged_uploads) == 1
    assert len(session.ingestion_requests) == 1


def test_file_upload_validation_and_title_sanitization(monkeypatch) -> None:
    monkeypatch.setenv("SOURCE_INGESTION_ENABLED", "true")
    session = _InMemorySession()
    client = _build_client(session)
    owner_headers = {"Authorization": f"Bearer {_make_token()}"}

    bad_ext = client.post(
        "/v1/studies/std_own_1/sources",
        headers=owner_headers,
        files={"file": ("script.exe", b"binary", "application/octet-stream")},
    )
    assert bad_ext.status_code == 422
    assert bad_ext.json()["error"]["code"] == "VALIDATION_FAILED"

    bad_mime = client.post(
        "/v1/studies/std_own_1/sources",
        headers=owner_headers,
        files={"file": ("report.pdf", b"not-a-pdf", "image/png")},
    )
    assert bad_mime.status_code == 422
    assert bad_mime.json()["error"]["code"] == "VALIDATION_FAILED"

    missing_file = client.post(
        "/v1/studies/std_own_1/sources",
        headers=owner_headers,
        data={"title": "Only a title"},
    )
    assert missing_file.status_code == 422
    assert missing_file.json()["error"]["code"] == "VALIDATION_FAILED"

    extra_field = client.post(
        "/v1/studies/std_own_1/sources",
        headers=owner_headers,
        files={"file": ("notes.txt", b"hello", "text/plain")},
        data={"extra": "nope"},
    )
    assert extra_field.status_code == 422
    assert extra_field.json()["error"]["code"] == "VALIDATION_FAILED"

    blank_html_title = client.post(
        "/v1/studies/std_own_1/sources",
        headers=owner_headers,
        files={"file": ("notes.txt", b"hello", "text/plain")},
        data={"title": "<b>   </b>"},
    )
    assert blank_html_title.status_code == 422
    assert blank_html_title.json()["error"]["code"] == "VALIDATION_FAILED"

    too_long_title = client.post(
        "/v1/studies/std_own_1/sources",
        headers=owner_headers,
        files={"file": ("notes.txt", b"hello", "text/plain")},
        data={"title": "x" * 301},
    )
    assert too_long_title.status_code == 422
    assert too_long_title.json()["error"]["code"] == "VALIDATION_FAILED"

    assert session.sources == []

    # Sanitized explicit title (strips HTML, preserves Bangla)
    clean_resp = client.post(
        "/v1/studies/std_own_1/sources",
        headers=owner_headers,
        files={"file": ("notes.txt", b"content-1", "text/plain")},
        data={"title": "  <b>বাজার গবেষণা</b> Report  "},
    )
    assert clean_resp.status_code == 202
    assert clean_resp.json()["title"] == "বাজার গবেষণা Report"

    # Safe filename-derived title strips directory traversal
    path_resp = client.post(
        "/v1/studies/std_own_1/sources",
        headers=owner_headers,
        files={"file": ("../../etc/<b>interview</b>.md", b"content-2", "text/markdown")},
    )
    assert path_resp.status_code == 202
    assert path_resp.json()["title"] == "interview.md"


def test_file_upload_duplicate_cross_study_reupload_and_rollback(monkeypatch) -> None:
    monkeypatch.setenv("SOURCE_INGESTION_ENABLED", "true")
    session = _InMemorySession()
    client = _build_client(session)
    owner_headers = {"Authorization": f"Bearer {_make_token()}"}

    payload = b"Identical market research bytes"
    first = client.post(
        "/v1/studies/std_own_1/sources",
        headers=owner_headers,
        files={"file": ("research.txt", payload, "text/plain")},
    )
    assert first.status_code == 202
    first_id = first.json()["id"]

    # Duplicate in same Study returns 422 and leaves no extra staged bytes or request
    dup = client.post(
        "/v1/studies/std_own_1/sources",
        headers=owner_headers,
        files={"file": ("copy.txt", payload, "text/plain")},
    )
    assert dup.status_code == 422
    assert dup.json()["error"]["code"] == "VALIDATION_FAILED"
    assert len(session.sources) == 1
    assert len(session.staged_uploads) == 1
    assert len(session.ingestion_requests) == 1

    # Same bytes in a different Study succeed
    other_study = client.post(
        "/v1/studies/std_own_2/sources",
        headers=owner_headers,
        files={"file": ("research.txt", payload, "text/plain")},
    )
    assert other_study.status_code == 202
    assert len(session.sources) == 2

    # Simulate terminal FAILED Source in std_own_1, delete it, then re-upload identical bytes
    session.sources[0]["status"] = "FAILED"
    deleted = client.delete(f"/v1/sources/{first_id}", headers=owner_headers)
    assert deleted.status_code == 204
    assert all(u["source_id"] != first_id for u in session.staged_uploads)
    assert all(r["source_id"] != first_id for r in session.ingestion_requests)

    reupload = client.post(
        "/v1/studies/std_own_1/sources",
        headers=owner_headers,
        files={"file": ("research-retry.txt", payload, "text/plain")},
    )
    assert reupload.status_code == 202

    # Rollback on failed staging insert or failed ingestion request insert
    for fail_kwargs in (
        {"fail_on_staging_insert": True},
        {"fail_on_request_insert": True},
    ):
        failing_session = _InMemorySession(**fail_kwargs)
        failing_client = _build_client(failing_session, raise_server_exceptions=False)
        failed_resp = failing_client.post(
            "/v1/studies/std_own_1/sources",
            headers=owner_headers,
            files={"file": ("notes.txt", b"rollback me", "text/plain")},
        )
        assert failed_resp.status_code == 500
        assert failing_session.sources == []
        assert failing_session.staged_uploads == []
        assert failing_session.ingestion_requests == []
        assert not failing_session.in_transaction()

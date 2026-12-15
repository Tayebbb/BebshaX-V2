"""Unit tests for Source list, SourceChunk detail, and Source deletion endpoints."""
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
    def __init__(self, rows: list[dict[str, Any]], scalar: Any = None) -> None:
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

    async def __aenter__(self) -> "_FakeTx":
        if not self._nested:
            self._session._in_tx = True
        return self

    async def __aexit__(self, exc_type, exc, tb) -> None:
        if not self._nested:
            self._session._in_tx = False


class _InMemorySession:
    """Minimal in-memory SQLAlchemy AsyncSession stub for Source API tests."""

    def __init__(self) -> None:
        self._in_tx = False
        self.study_for_update_locks: list[str] = []
        self.users: dict[str, dict[str, Any]] = {
            "usr_owner": {"id": "usr_owner", "firebase_uid": "uid-owner"},
            "usr_other": {"id": "usr_other", "firebase_uid": "uid-other"},
        }
        self.workspaces: dict[str, dict[str, Any]] = {
            "ws_own": {"id": "ws_own", "kind": "PERSONAL", "owner_user_id": "usr_owner"},
            "ws_other": {"id": "ws_other", "kind": "PERSONAL", "owner_user_id": "usr_other"},
            "ws_demo": {"id": "ws_demo", "kind": "DEMO", "owner_user_id": None},
        }
        now = datetime(2026, 12, 11, 9, 0, 0, tzinfo=timezone.utc)
        self.studies: list[dict[str, Any]] = [
            {
                "id": "std_own_1",
                "workspace_id": "ws_own",
                "title": "Own Study 1",
                "decision_question": "Should we launch meal kits in Dhaka?",
                "context": None,
                "market": {},
                "lang": "en",
                "persona_pack": "usa",
                "version": 1,
                "created_at": now,
                "updated_at": now,
            },
            {
                "id": "std_own_2",
                "workspace_id": "ws_own",
                "title": "Own Study 2",
                "decision_question": "Should we launch grocery delivery in Dhaka?",
                "context": None,
                "market": {},
                "lang": "en",
                "persona_pack": "usa",
                "version": 1,
                "created_at": now,
                "updated_at": now,
            },
            {
                "id": "std_other_1",
                "workspace_id": "ws_other",
                "title": "Other Study",
                "decision_question": "Foreign study question here?",
                "context": None,
                "market": {},
                "lang": "en",
                "persona_pack": "usa",
                "version": 1,
                "created_at": now,
                "updated_at": now,
            },
            {
                "id": "std_demo_1",
                "workspace_id": "ws_demo",
                "title": "Demo Study",
                "decision_question": "Demo study question here?",
                "context": None,
                "market": {},
                "lang": "en",
                "persona_pack": "usa",
                "version": 1,
                "created_at": now,
                "updated_at": now,
            },
        ]
        self.sources: list[dict[str, Any]] = []
        self.chunks: list[dict[str, Any]] = []
        self.runs: list[dict[str, Any]] = []
        self.briefs: list[dict[str, Any]] = []
        self.claims: list[dict[str, Any]] = []
        self.citations: list[dict[str, Any]] = []

    def in_transaction(self) -> bool:
        return self._in_tx

    def begin(self) -> _FakeTx:
        return _FakeTx(self, nested=False)

    def begin_nested(self) -> _FakeTx:
        return _FakeTx(self, nested=True)

    async def commit(self) -> None:
        self._in_tx = False

    async def execute(self, stmt: Any) -> _FakeResult:
        self._in_tx = True
        if isinstance(stmt, Select):
            return self._exec_select(stmt)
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
            src = next((s for s in self.sources if s["id"] == source_id), None)
            if src is None:
                return _FakeResult([])
            return _FakeResult(self._access_for_ws(src["workspace_id"], uid))

        if "FROM source_chunk JOIN workspace" in sql:
            chunk_id = params.get("id_1")
            source_id = params.get("source_id_1")
            uid = params.get("firebase_uid_1")
            chk = next(
                (c for c in self.chunks if c["id"] == chunk_id and c["source_id"] == source_id),
                None,
            )
            if chk is None:
                return _FakeResult([])
            return _FakeResult(self._access_for_ws(chk["workspace_id"], uid))

        if "EXISTS (SELECT run.id" in sql:
            ws_id = params.get("workspace_id_1")
            study_id = params.get("id_1")
            study = next(
                (s for s in self.studies if s["workspace_id"] == ws_id and s["id"] == study_id),
                None,
            )
            if study is None:
                return _FakeResult([])
            study_runs = [r for r in self.runs if r["workspace_id"] == ws_id and r["study_id"] == study_id]
            active = next(
                (
                    r["id"]
                    for r in study_runs
                    if r["status"] in {"PLANNING", "AWAITING_APPROVAL", "QUEUED", "RUNNING", "VERIFYING"}
                ),
                None,
            )
            return _FakeResult([{"has_runs": bool(study_runs), "active_run_id": active}])

        if "FROM source_chunk " in sql:
            ws_id = params.get("workspace_id_1")
            chunk_id = params.get("id_1")
            source_id = params.get("source_id_1")
            row = next(
                (
                    c
                    for c in self.chunks
                    if c["workspace_id"] == ws_id
                    and c["id"] == chunk_id
                    and (source_id is None or c["source_id"] == source_id)
                ),
                None,
            )
            return _FakeResult([row] if row else [])

        if "FROM source " in sql:
            ws_id = params.get("workspace_id_1")
            if "id_1" in params and "study_id_1" not in params:
                source_id = params["id_1"]
                row = next(
                    (s for s in self.sources if s["workspace_id"] == ws_id and s["id"] == source_id),
                    None,
                )
                return _FakeResult([row] if row else [])

            study_id = params.get("study_id_1")
            rows = [
                s
                for s in self.sources
                if s["workspace_id"] == ws_id and s["study_id"] == study_id
            ]
            rows.sort(key=lambda r: (r["created_at"], r["id"]), reverse=True)
            if "created_at_1" in params and "id_1" in params:
                cursor_ts = params["created_at_1"]
                cursor_id = params["id_1"]
                rows = [
                    r
                    for r in rows
                    if (r["created_at"] < cursor_ts)
                    or (r["created_at"] == cursor_ts and r["id"] < cursor_id)
                ]
            limit = stmt._limit_clause.value if stmt._limit_clause is not None else len(rows)
            return _FakeResult(rows[:limit])

        if "FROM study " in sql:
            ws_id = params.get("workspace_id_1")
            study_id = params.get("id_1")
            if stmt._for_update_arg is not None and study_id is not None:
                self.study_for_update_locks.append(study_id)
            row = next(
                (s for s in self.studies if s["workspace_id"] == ws_id and s["id"] == study_id),
                None,
            )
            return _FakeResult([row] if row else [])

        raise NotImplementedError(f"Unsupported select: {sql}")

    def _exec_delete(self, stmt: Delete) -> _FakeResult:
        params = stmt.compile().params
        table_name = stmt.table.name
        if table_name == "source":
            ws_id = params["workspace_id_1"]
            source_id = params["id_1"]
            before = len(self.sources)
            self.sources = [
                s for s in self.sources if not (s["workspace_id"] == ws_id and s["id"] == source_id)
            ]
            if len(self.sources) == before:
                return _FakeResult([], scalar=None)
            # Simulate ON DELETE CASCADE on source_chunk.
            self.chunks = [
                c
                for c in self.chunks
                if not (c["workspace_id"] == ws_id and c["source_id"] == source_id)
            ]
            return _FakeResult([], scalar=ws_id)
        raise NotImplementedError(f"Unsupported delete table: {table_name}")


def _build_client(session: _InMemorySession) -> TestClient:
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
    return TestClient(app)


def test_list_study_sources_returns_status_and_safe_error_message() -> None:
    session = _InMemorySession()
    t1 = datetime(2026, 12, 11, 9, 5, 0, tzinfo=timezone.utc)
    t2 = datetime(2026, 12, 11, 9, 6, 0, tzinfo=timezone.utc)
    session.sources.extend(
        [
            {
                "id": "src_ready_1",
                "workspace_id": "ws_own",
                "study_id": "std_own_1",
                "kind": "URL",
                "uri": "https://example.com/report",
                "title": "Market Report",
                "content_hash": "sha256:abc",
                "status": "READY",
                "bytes": 1024,
                "error_message": None,
                "fetched_at": t1,
                "created_at": t1,
            },
            {
                "id": "src_failed_2",
                "workspace_id": "ws_own",
                "study_id": "std_own_1",
                "kind": "URL",
                "uri": "https://blocked.example.com/private",
                "title": "Blocked Report",
                "content_hash": None,
                "status": "FAILED",
                "bytes": None,
                "error_message": "Fetch blocked by network policy.",
                "fetched_at": None,
                "created_at": t2,
            },
        ]
    )

    client = _build_client(session)
    resp = client.get(
        "/v1/studies/std_own_1/sources",
        headers={"Authorization": f"Bearer {_make_token()}"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["next_cursor"] is None
    assert [item["id"] for item in body["items"]] == ["src_failed_2", "src_ready_1"]
    assert body["items"][0]["status"] == "FAILED"
    assert body["items"][0]["error_message"] == "Fetch blocked by network policy."
    assert body["items"][1]["status"] == "READY"
    assert body["items"][1]["error_message"] is None


def test_list_study_sources_pagination_tied_timestamps_limits_and_wrong_study_cursor() -> None:
    session = _InMemorySession()
    tied_ts = datetime(2026, 12, 11, 10, 0, 0, tzinfo=timezone.utc)
    session.sources.extend(
        [
            {
                "id": "src_a",
                "workspace_id": "ws_own",
                "study_id": "std_own_1",
                "kind": "FILE",
                "uri": None,
                "title": "Source A",
                "content_hash": "sha256:a",
                "status": "READY",
                "bytes": 100,
                "error_message": None,
                "fetched_at": tied_ts,
                "created_at": tied_ts,
            },
            {
                "id": "src_c",
                "workspace_id": "ws_own",
                "study_id": "std_own_1",
                "kind": "FILE",
                "uri": None,
                "title": "Source C",
                "content_hash": "sha256:c",
                "status": "READY",
                "bytes": 100,
                "error_message": None,
                "fetched_at": tied_ts,
                "created_at": tied_ts,
            },
            {
                "id": "src_b",
                "workspace_id": "ws_own",
                "study_id": "std_own_1",
                "kind": "FILE",
                "uri": None,
                "title": "Source B",
                "content_hash": "sha256:b",
                "status": "PENDING",
                "bytes": 100,
                "error_message": None,
                "fetched_at": None,
                "created_at": tied_ts,
            },
        ]
    )

    client = _build_client(session)
    headers = {"Authorization": f"Bearer {_make_token()}"}

    page1 = client.get("/v1/studies/std_own_1/sources?limit=2", headers=headers)
    assert page1.status_code == 200
    body1 = page1.json()
    assert [item["id"] for item in body1["items"]] == ["src_c", "src_b"]
    assert body1["next_cursor"] is not None

    page2 = client.get(
        f"/v1/studies/std_own_1/sources?limit=2&cursor={body1['next_cursor']}",
        headers=headers,
    )
    assert page2.status_code == 200
    body2 = page2.json()
    assert [item["id"] for item in body2["items"]] == ["src_a"]
    assert body2["next_cursor"] is None

    # Cursor bound to std_own_1 must be rejected on std_own_2.
    wrong_study = client.get(
        f"/v1/studies/std_own_2/sources?cursor={body1['next_cursor']}",
        headers=headers,
    )
    assert wrong_study.status_code == 422
    assert wrong_study.json()["error"]["code"] == "VALIDATION_FAILED"

    # Malformed cursor and invalid limits return 422.
    for query in ("cursor=not-valid-base64!", "limit=0", "limit=101", "limit=abc"):
        bad = client.get(f"/v1/studies/std_own_1/sources?{query}", headers=headers)
        assert bad.status_code == 422
        assert bad.json()["error"]["code"] == "VALIDATION_FAILED"


def test_list_study_sources_access_checks_and_demo_read() -> None:
    session = _InMemorySession()
    t1 = datetime(2026, 12, 11, 9, 5, 0, tzinfo=timezone.utc)
    session.sources.append(
        {
            "id": "src_demo_1",
            "workspace_id": "ws_demo",
            "study_id": "std_demo_1",
            "kind": "URL",
            "uri": "https://example.com/demo",
            "title": "Demo Source",
            "content_hash": "sha256:demo",
            "status": "READY",
            "bytes": 512,
            "error_message": None,
            "fetched_at": t1,
            "created_at": t1,
        }
    )

    client = _build_client(session)
    owner_headers = {"Authorization": f"Bearer {_make_token()}"}
    new_user_headers = {"Authorization": f"Bearer {_make_token(sub='uid-new', email='new@example.com')}"}

    # DEMO read works even for a first-time visitor with no local User row.
    demo_resp = client.get("/v1/studies/std_demo_1/sources", headers=new_user_headers)
    assert demo_resp.status_code == 200
    assert [item["id"] for item in demo_resp.json()["items"]] == ["src_demo_1"]

    # Foreign and missing Studies return identical 404 even when query params are invalid.
    missing = client.get("/v1/studies/std_missing/sources?limit=999", headers=owner_headers)
    foreign = client.get("/v1/studies/std_other_1/sources?limit=999", headers=owner_headers)
    assert missing.status_code == 404
    assert foreign.status_code == 404
    assert missing.json()["error"]["code"] == foreign.json()["error"]["code"] == "NOT_FOUND"
    assert missing.json()["error"]["message"] == foreign.json()["error"]["message"]


def test_get_source_chunk_returns_text_offsets_and_404_for_mismatched_or_foreign() -> None:
    session = _InMemorySession()
    t1 = datetime(2026, 12, 11, 9, 5, 0, tzinfo=timezone.utc)
    session.sources.extend(
        [
            {
                "id": "src_own_1",
                "workspace_id": "ws_own",
                "study_id": "std_own_1",
                "kind": "URL",
                "uri": "https://example.com/1",
                "title": "Own 1",
                "content_hash": "sha256:1",
                "status": "READY",
                "bytes": 100,
                "error_message": None,
                "fetched_at": t1,
                "created_at": t1,
            },
            {
                "id": "src_own_2",
                "workspace_id": "ws_own",
                "study_id": "std_own_1",
                "kind": "URL",
                "uri": "https://example.com/2",
                "title": "Own 2",
                "content_hash": "sha256:2",
                "status": "READY",
                "bytes": 100,
                "error_message": None,
                "fetched_at": t1,
                "created_at": t1,
            },
            {
                "id": "src_other_1",
                "workspace_id": "ws_other",
                "study_id": "std_other_1",
                "kind": "URL",
                "uri": "https://example.com/other",
                "title": "Other 1",
                "content_hash": "sha256:other",
                "status": "READY",
                "bytes": 100,
                "error_message": None,
                "fetched_at": t1,
                "created_at": t1,
            },
            {
                "id": "src_demo_1",
                "workspace_id": "ws_demo",
                "study_id": "std_demo_1",
                "kind": "URL",
                "uri": "https://example.com/demo",
                "title": "Demo 1",
                "content_hash": "sha256:demo",
                "status": "READY",
                "bytes": 100,
                "error_message": None,
                "fetched_at": t1,
                "created_at": t1,
            },
        ]
    )
    session.chunks.extend(
        [
            {
                "id": "chk_own_1",
                "workspace_id": "ws_own",
                "source_id": "src_own_1",
                "ordinal": 0,
                "text": "Working parents spend 480 BDT per prepared family meal.",
                "char_start": 1024,
                "char_end": 1079,
                "created_at": t1,
            },
            {
                "id": "chk_other_1",
                "workspace_id": "ws_other",
                "source_id": "src_other_1",
                "ordinal": 0,
                "text": "Foreign chunk text",
                "char_start": 0,
                "char_end": 18,
                "created_at": t1,
            },
            {
                "id": "chk_demo_1",
                "workspace_id": "ws_demo",
                "source_id": "src_demo_1",
                "ordinal": 0,
                "text": "Demo chunk text",
                "char_start": 10,
                "char_end": 25,
                "created_at": t1,
            },
        ]
    )

    client = _build_client(session)
    owner_headers = {"Authorization": f"Bearer {_make_token()}"}
    new_user_headers = {"Authorization": f"Bearer {_make_token(sub='uid-new', email='new@example.com')}"}

    ok = client.get("/v1/sources/src_own_1/chunks/chk_own_1", headers=owner_headers)
    assert ok.status_code == 200
    assert ok.json() == {
        "id": "chk_own_1",
        "source_id": "src_own_1",
        "workspace_id": "ws_own",
        "ordinal": 0,
        "text": "Working parents spend 480 BDT per prepared family meal.",
        "char_start": 1024,
        "char_end": 1079,
        "created_at": "2026-12-11T09:05:00Z",
    }

    demo_ok = client.get("/v1/sources/src_demo_1/chunks/chk_demo_1", headers=new_user_headers)
    assert demo_ok.status_code == 200
    assert demo_ok.json()["id"] == "chk_demo_1"

    mismatched = client.get("/v1/sources/src_own_2/chunks/chk_own_1", headers=owner_headers)
    missing = client.get("/v1/sources/src_own_1/chunks/chk_missing", headers=owner_headers)
    foreign = client.get("/v1/sources/src_other_1/chunks/chk_other_1", headers=owner_headers)
    for resp in (mismatched, missing, foreign):
        assert resp.status_code == 404
        assert resp.json()["error"]["code"] == "NOT_FOUND"
        assert resp.json()["error"]["message"] == missing.json()["error"]["message"]


def test_delete_source_removes_chunks_and_preserves_brief_claims_citations() -> None:
    session = _InMemorySession()
    t1 = datetime(2026, 12, 11, 9, 5, 0, tzinfo=timezone.utc)
    session.sources.append(
        {
            "id": "src_own_1",
            "workspace_id": "ws_own",
            "study_id": "std_own_1",
            "kind": "URL",
            "uri": "https://example.com/1",
            "title": "Own 1",
            "content_hash": "sha256:1",
            "status": "READY",
            "bytes": 100,
            "error_message": None,
            "fetched_at": t1,
            "created_at": t1,
        }
    )
    session.chunks.extend(
        [
            {
                "id": "chk_own_1",
                "workspace_id": "ws_own",
                "source_id": "src_own_1",
                "ordinal": 0,
                "text": "Chunk 1 text",
                "char_start": 0,
                "char_end": 12,
                "created_at": t1,
            },
            {
                "id": "chk_own_2",
                "workspace_id": "ws_own",
                "source_id": "src_own_1",
                "ordinal": 1,
                "text": "Chunk 2 text",
                "char_start": 13,
                "char_end": 25,
                "created_at": t1,
            },
        ]
    )
    session.runs.append(
        {
            "id": "run_done_1",
            "workspace_id": "ws_own",
            "study_id": "std_own_1",
            "status": "SUCCEEDED",
            "created_at": t1,
        }
    )
    session.briefs.append(
        {
            "id": "brf_1",
            "workspace_id": "ws_own",
            "run_id": "run_done_1",
            "study_id": "std_own_1",
        }
    )
    session.claims.append(
        {
            "id": "clm_1",
            "workspace_id": "ws_own",
            "run_id": "run_done_1",
        }
    )
    session.citations.append(
        {
            "id": "cit_1",
            "workspace_id": "ws_own",
            "run_id": "run_done_1",
            "claim_id": "clm_1",
            "target_kind": "CHUNK",
            "target_id": "chk_own_1",
            "char_start": 0,
            "char_end": 12,
        }
    )

    client = _build_client(session)
    resp = client.delete(
        "/v1/sources/src_own_1",
        headers={"Authorization": f"Bearer {_make_token()}"},
    )
    assert resp.status_code == 204
    assert resp.content == b""
    assert session.study_for_update_locks == ["std_own_1"]
    assert session.sources == []
    assert session.chunks == []
    assert len(session.briefs) == 1
    assert len(session.claims) == 1
    assert session.citations == [
        {
            "id": "cit_1",
            "workspace_id": "ws_own",
            "run_id": "run_done_1",
            "claim_id": "clm_1",
            "target_kind": "CHUNK",
            "target_id": "chk_own_1",
            "char_start": 0,
            "char_end": 12,
        }
    ]


def test_delete_source_blocks_active_run_and_enforces_demo_and_404() -> None:
    session = _InMemorySession()
    t1 = datetime(2026, 12, 11, 9, 5, 0, tzinfo=timezone.utc)
    session.sources.extend(
        [
            {
                "id": "src_own_1",
                "workspace_id": "ws_own",
                "study_id": "std_own_1",
                "kind": "URL",
                "uri": "https://example.com/1",
                "title": "Own 1",
                "content_hash": "sha256:1",
                "status": "READY",
                "bytes": 100,
                "error_message": None,
                "fetched_at": t1,
                "created_at": t1,
            },
            {
                "id": "src_other_1",
                "workspace_id": "ws_other",
                "study_id": "std_other_1",
                "kind": "URL",
                "uri": "https://example.com/other",
                "title": "Other 1",
                "content_hash": "sha256:other",
                "status": "READY",
                "bytes": 100,
                "error_message": None,
                "fetched_at": t1,
                "created_at": t1,
            },
            {
                "id": "src_demo_1",
                "workspace_id": "ws_demo",
                "study_id": "std_demo_1",
                "kind": "URL",
                "uri": "https://example.com/demo",
                "title": "Demo 1",
                "content_hash": "sha256:demo",
                "status": "READY",
                "bytes": 100,
                "error_message": None,
                "fetched_at": t1,
                "created_at": t1,
            },
        ]
    )
    session.chunks.append(
        {
            "id": "chk_own_1",
            "workspace_id": "ws_own",
            "source_id": "src_own_1",
            "ordinal": 0,
            "text": "Chunk 1 text",
            "char_start": 0,
            "char_end": 12,
            "created_at": t1,
        }
    )
    session.runs.append(
        {
            "id": "run_active_1",
            "workspace_id": "ws_own",
            "study_id": "std_own_1",
            "status": "RUNNING",
            "created_at": t1,
        }
    )

    client = _build_client(session)
    owner_headers = {"Authorization": f"Bearer {_make_token()}"}

    conflict = client.delete("/v1/sources/src_own_1", headers=owner_headers)
    assert conflict.status_code == 409
    assert conflict.json()["error"]["code"] == "INVALID_STATE"
    assert session.study_for_update_locks == ["std_own_1"]
    assert len(session.sources) == 3
    assert len(session.chunks) == 1

    demo_forbidden = client.delete("/v1/sources/src_demo_1", headers=owner_headers)
    assert demo_forbidden.status_code == 403
    assert demo_forbidden.json()["error"]["code"] == "READ_ONLY_WORKSPACE"

    missing = client.delete("/v1/sources/src_missing", headers=owner_headers)
    foreign = client.delete("/v1/sources/src_other_1", headers=owner_headers)
    assert missing.status_code == 404
    assert foreign.status_code == 404
    assert missing.json()["error"]["code"] == foreign.json()["error"]["code"] == "NOT_FOUND"
    assert missing.json()["error"]["message"] == foreign.json()["error"]["message"]

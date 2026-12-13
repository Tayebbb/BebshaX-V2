"""Unit tests for Study creation, detail, and pagination endpoints."""
from __future__ import annotations

from datetime import datetime, timezone
import json
import time
from typing import Any
from uuid import uuid4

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

    def all(self) -> list[dict[str, Any]]:
        return list(self._rows)

    def __iter__(self):
        return iter(self._rows)


class _FakeResult:
    def __init__(self, rows: list[dict[str, Any]]) -> None:
        self._rows = rows

    def mappings(self) -> _FakeMappings:
        return _FakeMappings(self._rows)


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
    """Minimal in-memory SQLAlchemy AsyncSession stub for Study API tests."""

    def __init__(self) -> None:
        self._in_tx = False
        self.users: dict[str, dict[str, Any]] = {
            "usr_owner": {"id": "usr_owner", "firebase_uid": "uid-owner"},
            "usr_other": {"id": "usr_other", "firebase_uid": "uid-other"},
        }
        self.workspaces: dict[str, dict[str, Any]] = {
            "ws_own": {"id": "ws_own", "kind": "PERSONAL", "owner_user_id": "usr_owner"},
            "ws_other": {"id": "ws_other", "kind": "PERSONAL", "owner_user_id": "usr_other"},
            "ws_demo": {"id": "ws_demo", "kind": "DEMO", "owner_user_id": None},
        }
        self.studies: list[dict[str, Any]] = []
        self.scenarios: list[dict[str, Any]] = []
        self.runs: list[dict[str, Any]] = []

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
        if isinstance(stmt, Insert):
            return self._exec_insert(stmt)
        if isinstance(stmt, Select):
            return self._exec_select(stmt)
        raise NotImplementedError(f"Unsupported statement: {type(stmt)}")

    def _exec_insert(self, stmt: Insert) -> _FakeResult:
        table_name = stmt.table.name
        params = stmt.compile().params
        now = datetime.now(timezone.utc)
        if table_name == "study":
            row = {
                "id": f"std_{uuid4().hex[:24]}",
                "workspace_id": params["workspace_id"],
                "title": params["title"],
                "decision_question": params["decision_question"],
                "context": params.get("context"),
                "market": params["market"],
                "lang": params.get("lang", "en"),
                "persona_pack": params.get("persona_pack", "usa"),
                "version": 1,
                "created_at": now,
                "updated_at": now,
            }
            self.studies.append(row)
            return _FakeResult([row])
        if table_name == "scenario":
            row = {
                "id": f"scn_{uuid4().hex[:24]}",
                "workspace_id": params["workspace_id"],
                "study_id": params["study_id"],
                "position": params["position"],
                "label": params["label"],
                "description": params["description"],
                "created_at": now,
            }
            self.scenarios.append(row)
            return _FakeResult([row])
        raise NotImplementedError(f"Unsupported insert table: {table_name}")

    def _exec_select(self, stmt: Select) -> _FakeResult:
        params = stmt.compile().params
        sql = str(stmt)
        # Workspace access resolution query (workspace or resource->workspace)
        if "FROM workspace LEFT OUTER JOIN" in sql:
            ws_id = params.get("id_1")
            uid = params.get("firebase_uid_1")
            ws = self.workspaces.get(ws_id)
            if ws is None:
                return _FakeResult([])
            user = next((u for u in self.users.values() if u["firebase_uid"] == uid), None)
            if ws["kind"] == "DEMO":
                return _FakeResult(
                    [{"workspace_id": ws["id"], "kind": "DEMO", "user_id": user["id"] if user else None}]
                )
            if user is not None and ws["owner_user_id"] == user["id"]:
                return _FakeResult([{"workspace_id": ws["id"], "kind": "PERSONAL", "user_id": user["id"]}])
            return _FakeResult([])

        if "FROM study JOIN workspace" in sql:
            study_id = params.get("id_1")
            uid = params.get("firebase_uid_1")
            study = next((s for s in self.studies if s["id"] == study_id), None)
            if study is None:
                return _FakeResult([])
            ws = self.workspaces.get(study["workspace_id"])
            if ws is None:
                return _FakeResult([])
            user = next((u for u in self.users.values() if u["firebase_uid"] == uid), None)
            if ws["kind"] == "DEMO":
                return _FakeResult(
                    [{"workspace_id": ws["id"], "kind": "DEMO", "user_id": user["id"] if user else None}]
                )
            if user is not None and ws["owner_user_id"] == user["id"]:
                return _FakeResult([{"workspace_id": ws["id"], "kind": "PERSONAL", "user_id": user["id"]}])
            return _FakeResult([])

        # repo.study_run_state(study_id)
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

        # list_studies query (with scenario_count / latest_run_status)
        if "scenario_count" in sql and "latest_run_status" in sql:
            ws_id = params.get("workspace_id_1")
            rows = [s for s in self.studies if s["workspace_id"] == ws_id]
            rows.sort(key=lambda r: (r["created_at"], r["id"]), reverse=True)
            # Keyset filter if cursor params present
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
            rows = rows[:limit]
            out = []
            for s in rows:
                sc_count = sum(
                    1 for sc in self.scenarios if sc["workspace_id"] == ws_id and sc["study_id"] == s["id"]
                )
                study_runs = [
                    r for r in self.runs if r["workspace_id"] == ws_id and r["study_id"] == s["id"]
                ]
                study_runs.sort(key=lambda r: (r["created_at"], r["id"]), reverse=True)
                out.append(
                    {
                        **s,
                        "scenario_count": sc_count,
                        "latest_run_status": study_runs[0]["status"] if study_runs else None,
                    }
                )
            return _FakeResult(out)

        # repo.get(Study, id=...)
        if "FROM study \nWHERE study.workspace_id" in sql or "FROM study\nWHERE study.workspace_id" in sql:
            ws_id = params.get("workspace_id_1")
            study_id = params.get("id_1")
            rows = [s for s in self.studies if s["workspace_id"] == ws_id and s["id"] == study_id]
            return _FakeResult(rows)

        # repo.list(Scenario, study_id=...)
        if "FROM scenario" in sql:
            ws_id = params.get("workspace_id_1")
            study_id = params.get("study_id_1")
            rows = [
                sc
                for sc in self.scenarios
                if sc["workspace_id"] == ws_id and sc["study_id"] == study_id
            ]
            rows.sort(key=lambda r: (r["created_at"], r["id"]), reverse=True)
            return _FakeResult(rows)

        raise NotImplementedError(f"Unsupported select: {sql}")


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

    async def _override_session():
        yield session

    app.dependency_overrides[get_db_session] = _override_session
    return TestClient(app)


def test_create_study_returns_201_version_1_etag_and_cors_exposes_etag():
    session = _InMemorySession()
    client = _build_client(session)
    token = _make_token()

    resp = client.post(
        "/v1/workspaces/ws_own/studies",
        headers={"Authorization": f"Bearer {token}", "Origin": "http://localhost:5173"},
        json={
            "title": "Meal-kit pricing",
            "decision_question": "Which price point should we launch the weekly meal-kit at?",
            "market": {"region": "US", "age_min": 25, "age_max": 45},
            "scenarios": [
                {"label": "A: 450", "description": "Weekly kit at 450 BDT"},
            ],
        },
    )

    assert resp.status_code == 201
    assert resp.headers.get("ETag") == '"1"'
    assert "ETag" in resp.headers.get("Access-Control-Expose-Headers", "")
    body = resp.json()
    assert body["id"].startswith("std_")
    assert body["workspace_id"] == "ws_own"
    assert body["lang"] == "en"
    assert body["persona_pack"] == "usa"
    assert body["version"] == 1
    assert body["has_runs"] is False
    assert body["active_run_id"] is None
    assert len(body["scenarios"]) == 1
    assert body["scenarios"][0]["id"].startswith("scn_")
    assert body["scenarios"][0]["position"] == 1


def test_create_study_rejects_short_question_after_html_strip_e1():
    session = _InMemorySession()
    client = _build_client(session)
    token = _make_token()

    resp = client.post(
        "/v1/workspaces/ws_own/studies",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "title": "   ",
            "decision_question": "  <p>Too short</p><script>alert(1)</script>  ",
            "market": {"region": "US"},
            "scenarios": [{"label": "A", "description": "Desc A"}],
        },
    )

    assert resp.status_code == 422
    err = resp.json()["error"]
    assert err["code"] == "VALIDATION_FAILED"
    fields = {d["field"] for d in err["details"]}
    assert "body.title" in fields
    assert "body.decision_question" in fields
    assert session.studies == []


def test_create_study_cleans_html_and_preserves_bangla_e7():
    session = _InMemorySession()
    client = _build_client(session)
    token = _make_token()

    resp = client.post(
        "/v1/workspaces/ws_own/studies",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "title": "  <h1>ঢাকায় মিল-কিট</h1>  ",
            "decision_question": "  <p>ঢাকায় সপ্তাহিক মিল-কিটের সঠিক দাম কত হওয়া উচিত?</p>  ",
            "context": "  <div>প্রতিযোগীদের দাম <b>৪০০-৭০০</b> টাকা।</div> ",
            "lang": "bn",
            "persona_pack": "bn_in_proxy",
            "market": {"region": " <b>Dhaka</b> ", "occupation_keywords": [" <i>শিক্ষক</i> "]},
            "scenarios": [
                {"label": "  <b>প্যাকেজ ক</b> ", "description": " <p>৪৫০ টাকা</p> "},
                {"label": "প্যাকেজ খ", "description": "৬০০ টাকা"},
            ],
        },
    )

    assert resp.status_code == 201
    body = resp.json()
    assert body["title"] == "ঢাকায় মিল-কিট"
    assert body["decision_question"] == "ঢাকায় সপ্তাহিক মিল-কিটের সঠিক দাম কত হওয়া উচিত?"
    assert body["context"] == "প্রতিযোগীদের দাম ৪০০-৭০০ টাকা।"
    assert body["lang"] == "bn"
    assert body["persona_pack"] == "bn_in_proxy"
    assert body["market"]["region"] == "Dhaka"
    assert body["market"]["occupation_keywords"] == ["শিক্ষক"]
    assert body["scenarios"][0]["label"] == "প্যাকেজ ক"
    assert body["scenarios"][0]["description"] == "৪৫০ টাকা"


def test_create_study_rejects_invalid_scenario_counts_and_duplicate_labels_e5():
    session = _InMemorySession()
    client = _build_client(session)
    token = _make_token()
    base = {
        "title": "Pricing",
        "decision_question": "Which price point works best for urban families?",
        "market": {"region": "US"},
    }

    empty_resp = client.post(
        "/v1/workspaces/ws_own/studies",
        headers={"Authorization": f"Bearer {token}"},
        json={**base, "scenarios": []},
    )
    assert empty_resp.status_code == 422
    assert empty_resp.json()["error"]["code"] == "VALIDATION_FAILED"

    too_many_resp = client.post(
        "/v1/workspaces/ws_own/studies",
        headers={"Authorization": f"Bearer {token}"},
        json={
            **base,
            "scenarios": [
                {"label": "A", "description": "d1"},
                {"label": "B", "description": "d2"},
                {"label": "C", "description": "d3"},
                {"label": "D", "description": "d4"},
            ],
        },
    )
    assert too_many_resp.status_code == 422

    dup_resp = client.post(
        "/v1/workspaces/ws_own/studies",
        headers={"Authorization": f"Bearer {token}"},
        json={
            **base,
            "scenarios": [
                {"label": "Option A", "description": "d1"},
                {"label": "  <b>option a</b> ", "description": "d2"},
            ],
        },
    )
    assert dup_resp.status_code == 422
    assert dup_resp.json()["error"]["code"] == "VALIDATION_FAILED"


def test_create_study_ignores_client_ids_and_rejects_other_undeclared_fields_e6():
    session = _InMemorySession()
    client = _build_client(session)
    token = _make_token()

    ok_resp = client.post(
        "/v1/workspaces/ws_own/studies",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "id": "std_client_supplied",
            "title": "Pricing",
            "decision_question": "Which price point works best for urban families?",
            "market": {"region": "US"},
            "scenarios": [
                {"id": "scn_client_supplied", "label": "A", "description": "Desc A"},
            ],
        },
    )
    assert ok_resp.status_code == 201
    body = ok_resp.json()
    assert body["id"] != "std_client_supplied"
    assert body["scenarios"][0]["id"] != "scn_client_supplied"

    bad_resp = client.post(
        "/v1/workspaces/ws_own/studies",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "title": "Pricing",
            "decision_question": "Which price point works best for urban families?",
            "market": {"region": "US"},
            "unexpected_field": "reject me",
            "scenarios": [{"label": "A", "description": "Desc A"}],
        },
    )
    assert bad_resp.status_code == 422
    assert bad_resp.json()["error"]["code"] == "VALIDATION_FAILED"


def test_create_study_validates_market_age_range_and_enums():
    session = _InMemorySession()
    client = _build_client(session)
    token = _make_token()

    resp = client.post(
        "/v1/workspaces/ws_own/studies",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "title": "Pricing",
            "decision_question": "Which price point works best for urban families?",
            "lang": "fr",
            "persona_pack": "eu",
            "market": {"age_min": 50, "age_max": 30},
            "scenarios": [{"label": "A", "description": "Desc A"}],
        },
    )
    assert resp.status_code == 422
    assert resp.json()["error"]["code"] == "VALIDATION_FAILED"


def test_create_study_demo_returns_403_before_validation_and_foreign_missing_return_identical_404():
    session = _InMemorySession()
    client = _build_client(session)
    token = _make_token()

    # Invalid body on DEMO workspace must still fail with 403 READ_ONLY_WORKSPACE
    demo_resp = client.post(
        "/v1/workspaces/ws_demo/studies",
        headers={"Authorization": f"Bearer {token}"},
        json={},
    )
    assert demo_resp.status_code == 403
    assert demo_resp.json()["error"]["code"] == "READ_ONLY_WORKSPACE"
    assert session.studies == []
    assert session.scenarios == []

    missing_resp = client.post(
        "/v1/workspaces/ws_missing/studies",
        headers={"Authorization": f"Bearer {token}"},
        json={},
    )
    foreign_resp = client.post(
        "/v1/workspaces/ws_other/studies",
        headers={"Authorization": f"Bearer {token}"},
        json={},
    )
    assert missing_resp.status_code == 404
    assert foreign_resp.status_code == 404
    assert missing_resp.json()["error"]["code"] == "NOT_FOUND"
    assert foreign_resp.json()["error"]["code"] == "NOT_FOUND"
    assert missing_resp.json()["error"]["message"] == foreign_resp.json()["error"]["message"]


def test_get_study_own_demo_before_me_and_identical_404():
    session = _InMemorySession()
    now = datetime.now(timezone.utc)
    session.studies.extend(
        [
            {
                "id": "std_own1",
                "workspace_id": "ws_own",
                "title": "Own Study",
                "decision_question": "Which pricing tier maximizes retention?",
                "context": None,
                "market": {"region": "US"},
                "lang": "en",
                "persona_pack": "usa",
                "version": 3,
                "created_at": now,
                "updated_at": now,
            },
            {
                "id": "std_demo1",
                "workspace_id": "ws_demo",
                "title": "Demo Study",
                "decision_question": "Which pricing tier works best in Dhaka?",
                "context": "Demo context",
                "market": {"region": "BD"},
                "lang": "bn",
                "persona_pack": "bn_in_proxy",
                "version": 2,
                "created_at": now,
                "updated_at": now,
            },
            {
                "id": "std_other1",
                "workspace_id": "ws_other",
                "title": "Other Study",
                "decision_question": "Secret study question for other user.",
                "context": None,
                "market": {"region": "US"},
                "lang": "en",
                "persona_pack": "usa",
                "version": 1,
                "created_at": now,
                "updated_at": now,
            },
        ]
    )
    # Intentionally insert scenarios out of position order to verify ordering by position ASC
    session.scenarios.extend(
        [
            {
                "id": "scn_own_2",
                "workspace_id": "ws_own",
                "study_id": "std_own1",
                "position": 2,
                "label": "B",
                "description": "Second",
                "created_at": now,
            },
            {
                "id": "scn_own_1",
                "workspace_id": "ws_own",
                "study_id": "std_own1",
                "position": 1,
                "label": "A",
                "description": "First",
                "created_at": now,
            },
            {
                "id": "scn_demo_1",
                "workspace_id": "ws_demo",
                "study_id": "std_demo1",
                "position": 1,
                "label": "Demo A",
                "description": "Demo Desc",
                "created_at": now,
            },
        ]
    )
    session.runs.append(
        {
            "id": "run_own_active",
            "workspace_id": "ws_own",
            "study_id": "std_own1",
            "status": "RUNNING",
            "created_at": now,
        }
    )

    client = _build_client(session)
    owner_token = _make_token(sub="uid-owner")
    unprovisioned_visitor_token = _make_token(sub="uid-brand-new", email="new@example.com")

    own_resp = client.get("/v1/studies/std_own1", headers={"Authorization": f"Bearer {owner_token}"})
    assert own_resp.status_code == 200
    assert own_resp.headers.get("ETag") == '"3"'
    own_body = own_resp.json()
    assert own_body["version"] == 3
    assert own_body["has_runs"] is True
    assert own_body["active_run_id"] == "run_own_active"
    assert [s["position"] for s in own_body["scenarios"]] == [1, 2]
    assert [s["id"] for s in own_body["scenarios"]] == ["scn_own_1", "scn_own_2"]

    # First-time visitor before /v1/me can read DEMO Study detail
    demo_resp = client.get(
        "/v1/studies/std_demo1",
        headers={"Authorization": f"Bearer {unprovisioned_visitor_token}"},
    )
    assert demo_resp.status_code == 200
    assert demo_resp.headers.get("ETag") == '"2"'
    demo_body = demo_resp.json()
    assert demo_body["has_runs"] is False
    assert demo_body["active_run_id"] is None

    # Foreign and missing return identical 404
    missing_resp = client.get("/v1/studies/std_missing", headers={"Authorization": f"Bearer {owner_token}"})
    foreign_resp = client.get("/v1/studies/std_other1", headers={"Authorization": f"Bearer {owner_token}"})
    assert missing_resp.status_code == 404
    assert foreign_resp.status_code == 404
    assert missing_resp.json()["error"]["code"] == "NOT_FOUND"
    assert foreign_resp.json()["error"]["code"] == "NOT_FOUND"
    assert missing_resp.json()["error"]["message"] == foreign_resp.json()["error"]["message"]


def test_list_studies_pagination_tied_timestamps_and_summary_fields():
    session = _InMemorySession()
    t1 = datetime(2026, 12, 10, 10, 0, 0, tzinfo=timezone.utc)
    t2 = datetime(2026, 12, 11, 10, 0, 0, tzinfo=timezone.utc)
    # Two studies at t2 (tied timestamp) and one at t1, plus one in DEMO
    session.studies.extend(
        [
            {
                "id": "std_01A",
                "workspace_id": "ws_own",
                "title": "Oldest",
                "decision_question": "Oldest question long enough?",
                "context": None,
                "market": {"region": "US"},
                "lang": "en",
                "persona_pack": "usa",
                "version": 1,
                "created_at": t1,
                "updated_at": t1,
            },
            {
                "id": "std_02A",
                "workspace_id": "ws_own",
                "title": "Tied A",
                "decision_question": "Tied A question long enough?",
                "context": None,
                "market": {"region": "US"},
                "lang": "en",
                "persona_pack": "usa",
                "version": 2,
                "created_at": t2,
                "updated_at": t2,
            },
            {
                "id": "std_02B",
                "workspace_id": "ws_own",
                "title": "Tied B",
                "decision_question": "Tied B question long enough?",
                "context": None,
                "market": {"region": "BD"},
                "lang": "bn",
                "persona_pack": "bn_in_proxy",
                "version": 1,
                "created_at": t2,
                "updated_at": t2,
            },
            {
                "id": "std_demo_list",
                "workspace_id": "ws_demo",
                "title": "Demo List Study",
                "decision_question": "Demo question long enough?",
                "context": None,
                "market": {"region": "BD"},
                "lang": "bn",
                "persona_pack": "bn_in_proxy",
                "version": 1,
                "created_at": t2,
                "updated_at": t2,
            },
        ]
    )
    session.scenarios.extend(
        [
            {"id": "scn_1", "workspace_id": "ws_own", "study_id": "std_02B", "position": 1, "label": "A", "description": "d", "created_at": t2},
            {"id": "scn_2", "workspace_id": "ws_own", "study_id": "std_02B", "position": 2, "label": "B", "description": "d", "created_at": t2},
            {"id": "scn_3", "workspace_id": "ws_own", "study_id": "std_02A", "position": 1, "label": "A", "description": "d", "created_at": t2},
            {"id": "scn_4", "workspace_id": "ws_own", "study_id": "std_01A", "position": 1, "label": "A", "description": "d", "created_at": t1},
            {"id": "scn_5", "workspace_id": "ws_demo", "study_id": "std_demo_list", "position": 1, "label": "A", "description": "d", "created_at": t2},
        ]
    )
    session.runs.extend(
        [
            {"id": "run_old", "workspace_id": "ws_own", "study_id": "std_02B", "status": "FAILED_BUDGET", "created_at": t1},
            {"id": "run_new", "workspace_id": "ws_own", "study_id": "std_02B", "status": "PUBLISHED", "created_at": t2},
        ]
    )

    client = _build_client(session)
    token = _make_token(sub="uid-owner")

    page1 = client.get(
        "/v1/workspaces/ws_own/studies?limit=2",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert page1.status_code == 200
    body1 = page1.json()
    assert [item["id"] for item in body1["items"]] == ["std_02B", "std_02A"]
    assert body1["items"][0]["scenario_count"] == 2
    assert body1["items"][0]["latest_run_status"] == "PUBLISHED"
    assert body1["items"][1]["scenario_count"] == 1
    assert body1["items"][1]["latest_run_status"] is None
    assert isinstance(body1["next_cursor"], str)

    page2 = client.get(
        f"/v1/workspaces/ws_own/studies?limit=2&cursor={body1['next_cursor']}",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert page2.status_code == 200
    body2 = page2.json()
    assert [item["id"] for item in body2["items"]] == ["std_01A"]
    assert body2["next_cursor"] is None

    # Wrong-workspace cursor rejected with 422 VALIDATION_FAILED
    wrong_ws = client.get(
        f"/v1/workspaces/ws_demo/studies?cursor={body1['next_cursor']}",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert wrong_ws.status_code == 422
    assert wrong_ws.json()["error"]["code"] == "VALIDATION_FAILED"

    # Malformed cursor & invalid limits return 422 after access checks
    bad_cursor = client.get(
        "/v1/workspaces/ws_own/studies?cursor=not-a-valid-cursor",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert bad_cursor.status_code == 422
    assert bad_cursor.json()["error"]["code"] == "VALIDATION_FAILED"

    for bad_limit in ("0", "101", "abc"):
        bad_limit_resp = client.get(
            f"/v1/workspaces/ws_own/studies?limit={bad_limit}",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert bad_limit_resp.status_code == 422
        assert bad_limit_resp.json()["error"]["code"] == "VALIDATION_FAILED"

    # Access check runs BEFORE limit/cursor validation: foreign/missing workspace returns 404 even with bad limit/cursor
    foreign_bad = client.get(
        "/v1/workspaces/ws_other/studies?limit=0&cursor=bad",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert foreign_bad.status_code == 404
    assert foreign_bad.json()["error"]["code"] == "NOT_FOUND"





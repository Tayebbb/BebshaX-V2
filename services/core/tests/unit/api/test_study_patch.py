"""Unit tests for PATCH /v1/studies/{id} with version and Run-state checks."""
from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from typing import Any

from sqlalchemy.sql.dml import Delete, Update
from sqlalchemy.sql.selectable import Select

from tests.unit.api.test_studies import _InMemorySession, _build_client, _make_token


class _PatchInMemorySession(_InMemorySession):
    """Extends _InMemorySession with Update, Delete, and FOR UPDATE tracking."""

    def __init__(self) -> None:
        super().__init__()
        self.for_update_statements: list[str] = []
        self._study_lock = asyncio.Lock()

    async def execute(self, stmt: Any) -> Any:
        self._in_tx = True
        if isinstance(stmt, Select):
            sql = str(stmt)
            if "FOR UPDATE" in sql:
                self.for_update_statements.append(sql)
                await self._study_lock.acquire()
            return self._exec_select(stmt)
        if isinstance(stmt, Update):
            return self._exec_update(stmt)
        if isinstance(stmt, Delete):
            return self._exec_delete(stmt)
        return await super().execute(stmt)

    async def commit(self) -> None:
        await super().commit()
        if self._study_lock.locked():
            self._study_lock.release()

    def begin(self):
        parent = super().begin()
        return _LockReleasingTx(self, parent, nested=False)

    def begin_nested(self):
        parent = super().begin_nested()
        return _LockReleasingTx(self, parent, nested=True)

    def _exec_update(self, stmt: Update):
        from tests.unit.api.test_studies import _FakeResult

        table_name = stmt.table.name
        params = stmt.compile().params
        if table_name == "study":
            ws_id = params.get("workspace_id_1")
            study_id = params.get("id_1")
            for row in self.studies:
                if row["workspace_id"] == ws_id and row["id"] == study_id:
                    for key in (
                        "title",
                        "decision_question",
                        "context",
                        "lang",
                        "persona_pack",
                        "market",
                        "version",
                    ):
                        if key in params:
                            row[key] = params[key]
                    row["updated_at"] = datetime.now(timezone.utc)
                    return _FakeResult([dict(row)])
            return _FakeResult([])
        raise NotImplementedError(f"Unsupported update table: {table_name}")

    def _exec_delete(self, stmt: Delete):
        from tests.unit.api.test_studies import _FakeResult

        table_name = stmt.table.name
        params = stmt.compile().params
        if table_name == "scenario":
            ws_id = params.get("workspace_id_1")
            study_id = params.get("study_id_1")
            kept = []
            deleted = []
            for sc in self.scenarios:
                if sc["workspace_id"] == ws_id and sc["study_id"] == study_id:
                    deleted.append({"workspace_id": sc["workspace_id"]})
                else:
                    kept.append(sc)
            self.scenarios = kept
            return _FakeResult(deleted)
        raise NotImplementedError(f"Unsupported delete table: {table_name}")


class _LockReleasingTx:
    def __init__(self, session: _PatchInMemorySession, inner: Any, *, nested: bool) -> None:
        self._session = session
        self._inner = inner
        self._nested = nested

    async def __aenter__(self):
        await self._inner.__aenter__()
        return self

    async def __aexit__(self, exc_type, exc, tb) -> None:
        await self._inner.__aexit__(exc_type, exc, tb)
        if (not self._nested or exc_type is not None) and self._session._study_lock.locked():
            self._session._study_lock.release()


def _seed_study(
    session: _PatchInMemorySession,
    *,
    study_id: str = "std_1",
    workspace_id: str = "ws_own",
    version: int = 1,
    context: str | None = "Initial context",
) -> None:
    now = datetime(2026, 12, 13, 10, 0, tzinfo=timezone.utc)
    session.studies.append(
        {
            "id": study_id,
            "workspace_id": workspace_id,
            "title": "Original title",
            "decision_question": "Which price point should we launch the weekly meal-kit at?",
            "context": context,
            "market": {"region": "US", "age_min": 25, "age_max": 45},
            "lang": "en",
            "persona_pack": "usa",
            "version": version,
            "created_at": now,
            "updated_at": now,
        }
    )
    session.scenarios.extend(
        [
            {
                "id": "scn_old_1",
                "workspace_id": workspace_id,
                "study_id": study_id,
                "position": 1,
                "label": "A: 450",
                "description": "Weekly kit at 450",
                "created_at": now,
            },
            {
                "id": "scn_old_2",
                "workspace_id": workspace_id,
                "study_id": study_id,
                "position": 2,
                "label": "B: 600",
                "description": "Premium kit at 600",
                "created_at": now,
            },
        ]
    )


def test_patch_access_checks_run_before_header_and_body_validation():
    session = _PatchInMemorySession()
    _seed_study(session, study_id="std_other", workspace_id="ws_other")
    _seed_study(session, study_id="std_demo", workspace_id="ws_demo")
    client = _build_client(session)
    token = _make_token(sub="uid-owner")

    # Missing study -> 404 even without If-Match and with empty body
    missing = client.patch(
        "/v1/studies/std_missing",
        headers={"Authorization": f"Bearer {token}"},
        json={},
    )
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "NOT_FOUND"

    # Foreign study -> 404 even without If-Match and with empty body
    foreign = client.patch(
        "/v1/studies/std_other",
        headers={"Authorization": f"Bearer {token}"},
        json={},
    )
    assert foreign.status_code == 404
    assert foreign.json()["error"]["code"] == "NOT_FOUND"

    # DEMO study -> 403 READ_ONLY_WORKSPACE before If-Match or body validation
    demo = client.patch(
        "/v1/studies/std_demo",
        headers={"Authorization": f"Bearer {token}"},
        json={},
    )
    assert demo.status_code == 403
    assert demo.json()["error"]["code"] == "READ_ONLY_WORKSPACE"


def test_patch_scalar_fields_market_replace_context_clear_and_etag():
    session = _PatchInMemorySession()
    _seed_study(session, study_id="std_1", workspace_id="ws_own", version=1)
    client = _build_client(session)
    token = _make_token(sub="uid-owner")

    resp = client.patch(
        "/v1/studies/std_1",
        headers={
            "Authorization": f"Bearer {token}",
            "Origin": "http://localhost:5173",
            "If-Match": '"1"',
        },
        json={
            "id": "std_client_ignored",
            "title": "  <b>Updated</b> title  ",
            "context": None,
            "market": {"region": "BD", "age_min": 20, "age_max": 35},
        },
    )

    assert resp.status_code == 200
    assert resp.headers.get("ETag") == '"2"'
    assert "ETag" in resp.headers.get("Access-Control-Expose-Headers", "")
    body = resp.json()
    assert body["id"] == "std_1"
    assert body["title"] == "Updated title"
    assert body["decision_question"] == "Which price point should we launch the weekly meal-kit at?"
    assert body["context"] is None
    assert body["market"] == {"region": "BD", "age_min": 20, "age_max": 35}
    assert body["lang"] == "en"
    assert body["persona_pack"] == "usa"
    assert body["version"] == 2
    assert [s["id"] for s in body["scenarios"]] == ["scn_old_1", "scn_old_2"]


def test_patch_if_match_header_validation_and_raw_integer_support():
    session = _PatchInMemorySession()
    _seed_study(session, study_id="std_1", workspace_id="ws_own", version=1)
    client = _build_client(session)
    token = _make_token(sub="uid-owner")

    # Missing If-Match -> 422
    missing = client.patch(
        "/v1/studies/std_1",
        headers={"Authorization": f"Bearer {token}"},
        json={"title": "New title"},
    )
    assert missing.status_code == 422
    assert missing.json()["error"]["code"] == "VALIDATION_FAILED"

    # Malformed If-Match values -> 422
    for bad_header in ("", "0", '"0"', "-1", '"-1"', '"1', '1"', 'W/"1"', "abc", "01", '"01"'):
        resp = client.patch(
            "/v1/studies/std_1",
            headers={"Authorization": f"Bearer {token}", "If-Match": bad_header},
            json={"title": "New title"},
        )
        assert resp.status_code == 422, f"Expected 422 for If-Match={bad_header!r}"
        assert resp.json()["error"]["code"] == "VALIDATION_FAILED"

    # Raw positive integer If-Match -> 200
    raw_ok = client.patch(
        "/v1/studies/std_1",
        headers={"Authorization": f"Bearer {token}", "If-Match": "1"},
        json={"title": "Raw header title"},
    )
    assert raw_ok.status_code == 200
    assert raw_ok.headers.get("ETag") == '"2"'
    assert raw_ok.json()["version"] == 2


def test_patch_rejects_empty_edit_and_invalid_body_fields():
    session = _PatchInMemorySession()
    _seed_study(session, study_id="std_1", workspace_id="ws_own", version=1)
    client = _build_client(session)
    token = _make_token(sub="uid-owner")

    for empty_body in ({}, {"id": "std_client_only"}):
        resp = client.patch(
            "/v1/studies/std_1",
            headers={"Authorization": f"Bearer {token}", "If-Match": '"1"'},
            json=empty_body,
        )
        assert resp.status_code == 422
        assert resp.json()["error"]["code"] == "VALIDATION_FAILED"

    for bad_body in (
        {"decision_question": "<p>Too short</p>"},
        {"market": {"age_min": 50, "age_max": 30}},
        {"title": None},
        {"market": None},
        {"unexpected_field": "nope"},
    ):
        resp = client.patch(
            "/v1/studies/std_1",
            headers={"Authorization": f"Bearer {token}", "If-Match": '"1"'},
            json=bad_body,
        )
        assert resp.status_code == 422, f"Expected 422 for body={bad_body!r}"
        assert resp.json()["error"]["code"] == "VALIDATION_FAILED"


def test_patch_stale_version_returns_409_before_run_state_checks_and_locks_row():
    session = _PatchInMemorySession()
    _seed_study(session, study_id="std_1", workspace_id="ws_own", version=2)
    session.runs.append(
        {
            "id": "run_active",
            "workspace_id": "ws_own",
            "study_id": "std_1",
            "status": "RUNNING",
            "created_at": datetime(2026, 12, 13, 11, 0, tzinfo=timezone.utc),
        }
    )
    client = _build_client(session)
    token = _make_token(sub="uid-owner")

    resp = client.patch(
        "/v1/studies/std_1",
        headers={"Authorization": f"Bearer {token}", "If-Match": '"1"'},
        json={"title": "Stale edit"},
    )

    assert resp.status_code == 409
    assert resp.json()["error"]["code"] == "VERSION_CONFLICT"
    assert len(session.for_update_statements) == 1
    assert "FOR UPDATE" in session.for_update_statements[0]


def test_patch_concurrent_edits_yield_one_success_and_one_version_conflict():
    import pytest
    from bebshax.api.errors import ApiError
    from bebshax.api.studies.mutations import patch_study
    from bebshax.api.studies.schemas import StudyPatch
    from bebshax.api.workspaces import WorkspaceAccess

    shared_session = _PatchInMemorySession()
    _seed_study(shared_session, study_id="std_1", workspace_id="ws_own", version=1)

    class _ConcurrentSession(_PatchInMemorySession):
        def __init__(self, backing: _PatchInMemorySession) -> None:
            super().__init__()
            self.users = backing.users
            self.workspaces = backing.workspaces
            self.studies = backing.studies
            self.scenarios = backing.scenarios
            self.runs = backing.runs
            self._study_lock = backing._study_lock
            self.for_update_statements = backing.for_update_statements

        async def execute(self, stmt: Any) -> Any:
            result = await super().execute(stmt)
            if isinstance(stmt, Select) and "FOR UPDATE" in str(stmt):
                await asyncio.sleep(0.02)
            return result

    access = WorkspaceAccess(workspace_id="ws_own", kind="PERSONAL", user_id="usr_owner", read_only=False)

    async def _run_concurrent():
        s1 = _ConcurrentSession(shared_session)
        s2 = _ConcurrentSession(shared_session)
        return await asyncio.gather(
            patch_study(
                s1,
                access,
                "std_1",
                expected_version=1,
                payload=StudyPatch.model_validate({"title": "Edit one"}),
            ),
            patch_study(
                s2,
                access,
                "std_1",
                expected_version=1,
                payload=StudyPatch.model_validate({"title": "Edit two"}),
            ),
            return_exceptions=True,
        )

    results = asyncio.run(_run_concurrent())
    successes = [r for r in results if not isinstance(r, BaseException)]
    conflicts = [r for r in results if isinstance(r, ApiError)]
    assert len(successes) == 1
    assert len(conflicts) == 1
    assert successes[0].version == 2
    assert conflicts[0].status_code == 409
    assert conflicts[0].code == "VERSION_CONFLICT"


def test_patch_active_run_blocks_every_patch_with_409_invalid_state():
    for active_status in ("PLANNING", "AWAITING_APPROVAL", "QUEUED", "RUNNING", "VERIFYING"):
        session = _PatchInMemorySession()
        _seed_study(session, study_id="std_1", workspace_id="ws_own", version=1)
        session.runs.append(
            {
                "id": f"run_{active_status.lower()}",
                "workspace_id": "ws_own",
                "study_id": "std_1",
                "status": active_status,
                "created_at": datetime(2026, 12, 13, 11, 0, tzinfo=timezone.utc),
            }
        )
        client = _build_client(session)
        token = _make_token(sub="uid-owner")

        resp = client.patch(
            "/v1/studies/std_1",
            headers={"Authorization": f"Bearer {token}", "If-Match": '"1"'},
            json={"title": "Blocked edit"},
        )
        assert resp.status_code == 409, f"Expected 409 for active status {active_status}"
        assert resp.json()["error"]["code"] == "INVALID_STATE"
        assert session.studies[0]["version"] == 1


def test_patch_past_run_locks_lang_persona_pack_and_scenarios_even_when_matching():
    session = _PatchInMemorySession()
    _seed_study(session, study_id="std_1", workspace_id="ws_own", version=1)
    session.runs.append(
        {
            "id": "run_done",
            "workspace_id": "ws_own",
            "study_id": "std_1",
            "status": "PUBLISHED",
            "created_at": datetime(2026, 12, 13, 11, 0, tzinfo=timezone.utc),
        }
    )
    client = _build_client(session)
    token = _make_token(sub="uid-owner")

    for locked_payload in (
        {"lang": "en"},  # matches existing
        {"persona_pack": "usa"},  # matches existing
        {"scenarios": [{"label": "A: 450", "description": "Weekly kit at 450"}]},
    ):
        resp = client.patch(
            "/v1/studies/std_1",
            headers={"Authorization": f"Bearer {token}", "If-Match": '"1"'},
            json=locked_payload,
        )
        assert resp.status_code == 409, f"Expected 409 for {locked_payload!r}"
        assert resp.json()["error"]["code"] == "INVALID_STATE"
        assert session.studies[0]["version"] == 1

    # Allowed scalar update succeeds and increments version
    ok = client.patch(
        "/v1/studies/std_1",
        headers={"Authorization": f"Bearer {token}", "If-Match": '"1"'},
        json={"title": "Updated after run"},
    )
    assert ok.status_code == 200
    assert ok.headers.get("ETag") == '"2"'
    assert ok.json()["version"] == 2
    assert ok.json()["has_runs"] is True
    assert ok.json()["active_run_id"] is None


def test_patch_before_any_run_replaces_scenarios_atomically_and_allows_same_value_bump():
    session = _PatchInMemorySession()
    _seed_study(session, study_id="std_1", workspace_id="ws_own", version=1)
    client = _build_client(session)
    token = _make_token(sub="uid-owner")

    # Duplicate scenario labels (case-insensitive) and invalid counts -> 422
    dup_resp = client.patch(
        "/v1/studies/std_1",
        headers={"Authorization": f"Bearer {token}", "If-Match": '"1"'},
        json={
            "scenarios": [
                {"label": "Alpha", "description": "First"},
                {"label": "alpha", "description": "Duplicate"},
            ]
        },
    )
    assert dup_resp.status_code == 422
    assert dup_resp.json()["error"]["code"] == "VALIDATION_FAILED"

    empty_scenarios = client.patch(
        "/v1/studies/std_1",
        headers={"Authorization": f"Bearer {token}", "If-Match": '"1"'},
        json={"scenarios": []},
    )
    assert empty_scenarios.status_code == 422
    assert empty_scenarios.json()["error"]["code"] == "VALIDATION_FAILED"

    # Replace scenarios + update lang & persona_pack
    resp = client.patch(
        "/v1/studies/std_1",
        headers={"Authorization": f"Bearer {token}", "If-Match": '"1"'},
        json={
            "lang": "bn",
            "persona_pack": "bn_in_proxy",
            "scenarios": [
                {"id": "scn_client_1", "label": "First", "description": "Desc 1"},
                {"id": "scn_client_2", "label": "Second", "description": "Desc 2"},
                {"id": "scn_client_3", "label": "Third", "description": "Desc 3"},
            ],
        },
    )
    assert resp.status_code == 200
    assert resp.headers.get("ETag") == '"2"'
    body = resp.json()
    assert body["lang"] == "bn"
    assert body["persona_pack"] == "bn_in_proxy"
    assert body["version"] == 2
    assert len(body["scenarios"]) == 3
    assert [s["position"] for s in body["scenarios"]] == [1, 2, 3]
    assert [s["label"] for s in body["scenarios"]] == ["First", "Second", "Third"]
    for s in body["scenarios"]:
        assert s["id"].startswith("scn_")
        assert s["id"] not in {"scn_old_1", "scn_old_2", "scn_client_1", "scn_client_2", "scn_client_3"}
    assert len(session.scenarios) == 3

    # Supplying the existing value of an editable field still increments version once
    noop_value = client.patch(
        "/v1/studies/std_1",
        headers={"Authorization": f"Bearer {token}", "If-Match": '"2"'},
        json={"title": "Original title"},
    )
    assert noop_value.status_code == 200
    assert noop_value.headers.get("ETag") == '"3"'
    assert noop_value.json()["version"] == 3


def test_openapi_patch_contract_and_if_match_grammar():
    from pathlib import Path
    import re
    import yaml

    repo_root = Path(__file__).resolve().parents[5]
    spec = yaml.safe_load((repo_root / "contracts" / "openapi.yaml").read_text(encoding="utf-8"))

    if_match_schema = spec["components"]["parameters"]["IfMatchHeader"]["schema"]
    pattern = re.compile(if_match_schema["pattern"])
    for valid in ("1", "42", '"1"', '"42"'):
        assert pattern.fullmatch(valid) is not None, f"Expected valid If-Match: {valid!r}"
    for invalid in ("", "0", '"0"', "-1", '"-1"', '"1', '1"', 'W/"1"', "01", '"01"', "abc"):
        assert pattern.fullmatch(invalid) is None, f"Expected invalid If-Match: {invalid!r}"

    study_patch = spec["components"]["schemas"]["StudyPatch"]
    assert study_patch["minProperties"] == 1
    assert study_patch["additionalProperties"] is False
    assert "id" in study_patch["properties"]





"""Unit tests for DELETE /v1/studies/{id} with version, Run-state, and access checks."""
from __future__ import annotations

from typing import Any

from sqlalchemy.sql.dml import Delete

from tests.unit.api.test_studies import _build_client, _make_token
from tests.unit.api.test_study_patch import _PatchInMemorySession


class _DeleteFakeResult:
    def __init__(self, rows: list[dict[str, Any]]) -> None:
        self._rows = rows

    def scalar_one_or_none(self) -> Any:
        if not self._rows:
            return None
        return next(iter(self._rows[0].values()))


class _DeleteInMemorySession(_PatchInMemorySession):
    """Extends _PatchInMemorySession with Study cascade deletion."""

    def _exec_delete(self, stmt: Delete) -> Any:
        table_name = stmt.table.name
        params = stmt.compile().params
        if table_name == "study":
            ws_id = params.get("workspace_id_1")
            study_id = params.get("id_1")
            kept_studies = []
            deleted = []
            for study in self.studies:
                if study["workspace_id"] == ws_id and study["id"] == study_id:
                    deleted.append({"workspace_id": study["workspace_id"]})
                else:
                    kept_studies.append(study)
            if not deleted:
                return _DeleteFakeResult([])
            self.studies = kept_studies
            self.scenarios = [
                row
                for row in self.scenarios
                if not (row["workspace_id"] == ws_id and row["study_id"] == study_id)
            ]
            self.runs = [
                row
                for row in self.runs
                if not (row["workspace_id"] == ws_id and row["study_id"] == study_id)
            ]
            return _DeleteFakeResult(deleted)
        return super()._exec_delete(stmt)


def _create_study(client: Any, ws_id: str, token: str) -> dict[str, Any]:
    res = client.post(
        f"/v1/workspaces/{ws_id}/studies",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "title": "Study to delete",
            "decision_question": "Should we launch the new product tier this quarter?",
            "market": {"region": "US", "age_min": 25, "age_max": 45},
            "scenarios": [
                {"label": "Launch", "description": "Launch the tier"},
            ],
        },
    )
    assert res.status_code == 201
    return res.json()


def test_delete_study_with_matching_if_match_returns_204_and_removes_study() -> None:
    session = _DeleteInMemorySession()
    client = _build_client(session)
    token = _make_token("uid-owner")

    study = _create_study(client, "ws_own", token)

    res = client.delete(
        f"/v1/studies/{study['id']}",
        headers={"Authorization": f"Bearer {token}", "If-Match": '"1"'},
    )
    assert res.status_code == 204
    assert res.content == b""

    get_res = client.get(
        f"/v1/studies/{study['id']}",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert get_res.status_code == 404
    assert session.studies == []
    assert session.scenarios == []


def test_delete_access_checks_run_before_if_match_validation() -> None:
    session = _DeleteInMemorySession()
    client = _build_client(session)
    owner_token = _make_token("uid-owner")
    other_token = _make_token("uid-other")

    other_study = _create_study(client, "ws_other", other_token)
    demo_study = {
        "id": "std_demo_1",
        "workspace_id": "ws_demo",
        "title": "Demo study",
        "decision_question": "Should we launch the demo product tier this quarter?",
        "context": None,
        "market": {"region": "US", "age_min": 25, "age_max": 45},
        "lang": "en",
        "persona_pack": "usa",
        "version": 1,
        "created_at": other_study["created_at"],
        "updated_at": other_study["updated_at"],
    }
    session.studies.append(demo_study)

    # Missing Study without If-Match -> 404 NOT_FOUND
    missing = client.delete(
        "/v1/studies/std_missing",
        headers={"Authorization": f"Bearer {owner_token}"},
    )
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "NOT_FOUND"

    # Foreign Study without If-Match -> identical 404 NOT_FOUND
    foreign = client.delete(
        f"/v1/studies/{other_study['id']}",
        headers={"Authorization": f"Bearer {owner_token}"},
    )
    assert foreign.status_code == 404
    assert foreign.json()["error"]["code"] == "NOT_FOUND"

    # DEMO Study without If-Match -> 403 READ_ONLY_WORKSPACE, Study remains intact
    demo = client.delete(
        "/v1/studies/std_demo_1",
        headers={"Authorization": f"Bearer {owner_token}"},
    )
    assert demo.status_code == 403
    assert demo.json()["error"]["code"] == "READ_ONLY_WORKSPACE"
    assert len(session.studies) == 2


def test_delete_missing_or_malformed_if_match_returns_422_and_preserves_study() -> None:
    session = _DeleteInMemorySession()
    client = _build_client(session)
    token = _make_token("uid-owner")
    study = _create_study(client, "ws_own", token)

    for headers in [
        {"Authorization": f"Bearer {token}"},
        {"Authorization": f"Bearer {token}", "If-Match": ""},
        {"Authorization": f"Bearer {token}", "If-Match": "0"},
        {"Authorization": f"Bearer {token}", "If-Match": '"0"'},
        {"Authorization": f"Bearer {token}", "If-Match": "-1"},
        {"Authorization": f"Bearer {token}", "If-Match": 'W/"1"'},
        {"Authorization": f"Bearer {token}", "If-Match": "abc"},
    ]:
        res = client.delete(f"/v1/studies/{study['id']}", headers=headers)
        assert res.status_code == 422
        assert res.json()["error"]["code"] == "VALIDATION_FAILED"

    assert len(session.studies) == 1
    assert len(session.scenarios) == 1

    # Raw positive integer If-Match also succeeds
    ok = client.delete(
        f"/v1/studies/{study['id']}",
        headers={"Authorization": f"Bearer {token}", "If-Match": "1"},
    )
    assert ok.status_code == 204
    assert session.studies == []


def test_delete_stale_version_returns_409_version_conflict_before_run_state_check() -> None:
    session = _DeleteInMemorySession()
    client = _build_client(session)
    token = _make_token("uid-owner")
    study = _create_study(client, "ws_own", token)

    # Bump Study version to 2 and attach an active Run
    session.studies[0]["version"] = 2
    session.runs.append(
        {
            "id": "run_active_1",
            "workspace_id": "ws_own",
            "study_id": study["id"],
            "status": "RUNNING",
        }
    )

    res = client.delete(
        f"/v1/studies/{study['id']}",
        headers={"Authorization": f"Bearer {token}", "If-Match": '"1"'},
    )
    assert res.status_code == 409
    assert res.json()["error"]["code"] == "VERSION_CONFLICT"
    assert any("FOR UPDATE" in stmt for stmt in session.for_update_statements)
    assert len(session.studies) == 1
    assert len(session.scenarios) == 1
    assert len(session.runs) == 1


def test_delete_blocked_during_active_run_and_allowed_after_terminal_run() -> None:
    session = _DeleteInMemorySession()
    client = _build_client(session)
    token = _make_token("uid-owner")
    study = _create_study(client, "ws_own", token)

    session.runs.append(
        {
            "id": "run_1",
            "workspace_id": "ws_own",
            "study_id": study["id"],
            "status": "PLANNING",
        }
    )

    blocked = client.delete(
        f"/v1/studies/{study['id']}",
        headers={"Authorization": f"Bearer {token}", "If-Match": '"1"'},
    )
    assert blocked.status_code == 409
    assert blocked.json()["error"]["code"] == "INVALID_STATE"
    assert len(session.studies) == 1
    assert len(session.scenarios) == 1
    assert len(session.runs) == 1

    # Transition Run to a terminal state -> delete now succeeds
    session.runs[0]["status"] = "PUBLISHED"
    allowed = client.delete(
        f"/v1/studies/{study['id']}",
        headers={"Authorization": f"Bearer {token}", "If-Match": '"1"'},
    )
    assert allowed.status_code == 204
    assert session.studies == []
    assert session.scenarios == []
    assert session.runs == []

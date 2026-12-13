"""Unit tests for DEMO workspace bootstrap and workspace/resource access dependencies."""
from __future__ import annotations

import json
import time
from typing import Annotated, Any

from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi import APIRouter, Body, Depends
from fastapi.testclient import TestClient
import httpx
import jwt
from jwt.algorithms import RSAAlgorithm
import pytest

from bebshax.api.auth.verifier import FirebaseTokenVerifier
from bebshax.api.db import get_db_session
from bebshax.api.workspaces import (
    WorkspaceAccess,
    ensure_demo_workspace,
    require_resource_access,
    require_workspace_read,
    require_workspace_write,
)
from bebshax.api.workspaces.bootstrap import main as bootstrap_main
from bebshax.data.models.sources import SourceChunk
from bebshax.data.models.studies import Study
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


def _make_token(sub: str = "uid-visitor-1", email: str = "visitor@example.com") -> str:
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


class _MappingResult:
    def __init__(self, row: dict[str, Any] | None) -> None:
        self._row = row

    def mappings(self) -> "_MappingResult":
        return self

    def one_or_none(self) -> dict[str, Any] | None:
        return self._row


class _FakeAsyncSession:
    def __init__(self, rows_by_call: list[dict[str, Any] | None]) -> None:
        self._rows = list(rows_by_call)
        self.executed: list[Any] = []

    async def execute(self, stmt: Any) -> _MappingResult:
        self.executed.append(stmt)
        row = self._rows.pop(0) if self._rows else None
        return _MappingResult(row)


def _build_test_client(session: _FakeAsyncSession) -> TestClient:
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

    probe = APIRouter(prefix="/v1/_test")

    @probe.get("/workspaces/{ws}")
    async def read_ws(access: Annotated[WorkspaceAccess, Depends(require_workspace_read)]):
        return {
            "workspace_id": access.workspace_id,
            "kind": access.kind,
            "read_only": access.read_only,
            "user_id": access.user_id,
        }

    @probe.post("/workspaces/{ws}/mutate")
    async def write_ws(
        access: Annotated[WorkspaceAccess, Depends(require_workspace_write)],
        payload: Annotated[dict[str, Any] | None, Body()] = None,
    ):
        # Must not be reached when DEMO workspace is read-only.
        if (payload or {}).get("invalid"):
            raise AssertionError("Route validation/logic ran before READ_ONLY_WORKSPACE check")
        return {"workspace_id": access.workspace_id, "read_only": access.read_only}

    @probe.patch("/studies/{id}")
    async def patch_study(
        access: Annotated[WorkspaceAccess, Depends(require_resource_access(Study, writable=True))],
    ):
        return {"workspace_id": access.workspace_id}

    @probe.get("/sources/{source_id}/chunks/{chunk_id}")
    async def get_chunk(
        access: Annotated[
            WorkspaceAccess,
            Depends(
                require_resource_access(
                    SourceChunk,
                    writable=False,
                    id_param="chunk_id",
                    parent_param="source_id",
                    parent_column=SourceChunk.source_id,
                )
            ),
        ],
    ):
        return {"workspace_id": access.workspace_id, "kind": access.kind}

    app.include_router(probe)
    return TestClient(app)


def test_bootstrap_validation_and_cli_without_dsn(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    assert bootstrap_main([]) == 1

    with pytest.raises(ValueError, match="blank"):
        import asyncio

        asyncio.run(ensure_demo_workspace(_FakeAsyncSession([]), name="   "))  # type: ignore[arg-type]


def test_require_resource_access_validates_parent_arguments():
    with pytest.raises(ValueError, match="parent_param and parent_column"):
        require_resource_access(SourceChunk, parent_param="source_id")


def test_demo_read_allowed_without_user_row_and_mutation_returns_403():
    token = _make_token()
    session = _FakeAsyncSession(
        [
            {"workspace_id": "ws_demo_1", "kind": "DEMO", "user_id": None},
            {"workspace_id": "ws_demo_1", "kind": "DEMO", "user_id": None},
            {"workspace_id": "ws_demo_1", "kind": "DEMO", "user_id": None},
        ]
    )
    client = _build_test_client(session)

    read_resp = client.get("/v1/_test/workspaces/ws_demo_1", headers={"Authorization": f"Bearer {token}"})
    assert read_resp.status_code == 200
    assert read_resp.json() == {
        "workspace_id": "ws_demo_1",
        "kind": "DEMO",
        "read_only": True,
        "user_id": None,
    }

    write_resp = client.post(
        "/v1/_test/workspaces/ws_demo_1/mutate",
        headers={"Authorization": f"Bearer {token}"},
        json={"invalid": True},
    )
    assert write_resp.status_code == 403
    err = write_resp.json()["error"]
    assert err["code"] == "READ_ONLY_WORKSPACE"
    assert write_resp.headers["X-Request-Id"] == err["request_id"]

    patch_resp = client.patch("/v1/_test/studies/std_demo_1", headers={"Authorization": f"Bearer {token}"})
    assert patch_resp.status_code == 403
    assert patch_resp.json()["error"]["code"] == "READ_ONLY_WORKSPACE"


def test_missing_or_foreign_workspace_and_nested_chunk_return_identical_404():
    token = _make_token()
    session = _FakeAsyncSession([None, None])
    client = _build_test_client(session)

    r1 = client.get("/v1/_test/workspaces/ws_missing", headers={"Authorization": f"Bearer {token}"})
    r2 = client.get(
        "/v1/_test/sources/src_1/chunks/chk_other",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert r1.status_code == 404
    assert r2.status_code == 404

    e1 = {k: v for k, v in r1.json()["error"].items() if k != "request_id"}
    e2 = {k: v for k, v in r2.json()["error"].items() if k != "request_id"}
    assert e1 == e2 == {
        "code": "NOT_FOUND",
        "message": "Resource not found.",
        "details": [],
        "retry_after_s": None,
    }


def test_personal_workspace_access_succeeds():
    token = _make_token()
    session = _FakeAsyncSession([{"workspace_id": "ws_own_1", "kind": "PERSONAL", "user_id": "usr_1"}])
    client = _build_test_client(session)

    resp = client.post(
        "/v1/_test/workspaces/ws_own_1/mutate",
        headers={"Authorization": f"Bearer {token}"},
        json={},
    )
    assert resp.status_code == 200
    assert resp.json() == {"workspace_id": "ws_own_1", "read_only": False}

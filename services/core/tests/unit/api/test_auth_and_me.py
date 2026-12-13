"""Unit tests for /v1 auth, error envelope, and /v1/me."""
from __future__ import annotations

import json
import time
from typing import Any

from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient
import httpx
import jwt
from jwt.algorithms import RSAAlgorithm
import pytest

from bebshax.api.auth.verifier import FirebaseTokenVerifier
from bebshax.api.me.service import personal_workspace_name, resolve_display_name
from bebshax.obs.health import create_app

_PROJECT_ID = "bebshax-test-proj"
_KID = "test-kid-1"


def _generate_rsa_pair():
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    public_jwk = json.loads(RSAAlgorithm.to_jwk(private_key.public_key()))
    public_jwk["kid"] = _KID
    public_jwk["use"] = "sig"
    public_jwk["alg"] = "RS256"
    return private_key, {"keys": [public_jwk]}


_PRIVATE_KEY, _JWKS_PAYLOAD = _generate_rsa_pair()
_OTHER_PRIVATE_KEY, _ = _generate_rsa_pair()


def _make_token(
    *,
    private_key=_PRIVATE_KEY,
    kid: str = _KID,
    aud: str = _PROJECT_ID,
    iss: str = f"https://securetoken.google.com/{_PROJECT_ID}",
    sub: str = "firebase-uid-123",
    email: Any = "founder@example.com",
    name: str | None = "Ayesha Rahman",
    exp_offset_s: int = 3600,
    iat_offset_s: int = -10,
) -> str:
    now = int(time.time())
    payload: dict[str, Any] = {
        "aud": aud,
        "iss": iss,
        "sub": sub,
        "iat": now + iat_offset_s,
        "exp": now + exp_offset_s,
    }
    if email is not None:
        payload["email"] = email
    if name is not None:
        payload["name"] = name
    return jwt.encode(payload, private_key, algorithm="RS256", headers={"kid": kid})


def _jwks_transport(payload: dict[str, Any] = _JWKS_PAYLOAD, status_code: int = 200) -> httpx.MockTransport:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            status_code,
            json=payload,
            headers={"Cache-Control": "public, max-age=3600"},
        )

    return httpx.MockTransport(handler)


def _assert_error_envelope(resp, *, status_code: int, code: str) -> None:
    assert resp.status_code == status_code
    err = resp.json()["error"]
    assert err["code"] == code
    assert isinstance(err["message"], str) and err["message"]
    assert isinstance(err["details"], list)
    assert isinstance(err["request_id"], str) and 1 <= len(err["request_id"]) <= 128
    assert err["retry_after_s"] is None
    assert resp.headers.get("X-Request-Id") == err["request_id"]


def test_missing_bearer_token_returns_401_error_envelope(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setenv("FIREBASE_PROJECT_ID", _PROJECT_ID)
    client = TestClient(create_app())

    assert client.get("/healthz").status_code == 200
    assert client.get("/readyz").status_code == 503

    resp = client.get("/v1/me")
    _assert_error_envelope(resp, status_code=401, code="UNAUTHENTICATED")


@pytest.mark.parametrize(
    "headers",
    [
        {"Authorization": "Basic abc123"},
        {"Authorization": "Bearer "},
        {"Authorization": "Bearer not.a.jwt"},
        {"Authorization": f"Bearer {_make_token(exp_offset_s=-60)}"},
        {"Authorization": f"Bearer {_make_token(private_key=_OTHER_PRIVATE_KEY)}"},
        {"Authorization": f"Bearer {_make_token(aud='wrong-project')}"},
        {"Authorization": f"Bearer {_make_token(iss='https://securetoken.google.com/wrong-project')}"},
        {"Authorization": f"Bearer {_make_token(kid='unknown-kid')}"},
        {"Authorization": f"Bearer {_make_token(email=None)}"},
        {"Authorization": f"Bearer {_make_token(email='   ')}"},
        {"Authorization": f"Bearer {_make_token(email='not-an-email')}"},
    ],
)
def test_invalid_firebase_tokens_return_401(monkeypatch, headers):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    app = create_app()
    app.state.token_verifier = FirebaseTokenVerifier(_PROJECT_ID, transport=_jwks_transport())
    client = TestClient(app)

    resp = client.get("/v1/me", headers=headers)
    _assert_error_envelope(resp, status_code=401, code="UNAUTHENTICATED")


def test_verifier_returns_503_when_project_id_missing(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("FIREBASE_PROJECT_ID", raising=False)
    client = TestClient(create_app())

    resp = client.get("/v1/me", headers={"Authorization": f"Bearer {_make_token()}"})
    _assert_error_envelope(resp, status_code=503, code="UNAVAILABLE")


def test_verifier_returns_503_when_jwks_unreachable(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)

    def failing_handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("network down", request=request)

    app = create_app()
    app.state.token_verifier = FirebaseTokenVerifier(
        _PROJECT_ID,
        transport=httpx.MockTransport(failing_handler),
    )
    client = TestClient(app)

    resp = client.get("/v1/me", headers={"Authorization": f"Bearer {_make_token()}"})
    _assert_error_envelope(resp, status_code=503, code="UNAVAILABLE")


def test_display_name_and_workspace_name_bounds():
    assert resolve_display_name("  Ayesha Rahman  ", "ayesha@example.com") == "Ayesha Rahman"
    assert resolve_display_name(None, "founder.name@example.com") == "founder.name"
    assert resolve_display_name("   ", "founder.name@example.com") == "founder.name"

    long_local = "a" * 150
    bounded = resolve_display_name("", f"{long_local}@example.com")
    assert len(bounded) == 120

    ws_name = personal_workspace_name(bounded)
    assert len(ws_name) == 120
    assert ws_name.endswith("'s Workspace")


def test_valid_token_without_database_returns_503_and_propagates_request_id(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    app = create_app()
    app.state.token_verifier = FirebaseTokenVerifier(_PROJECT_ID, transport=_jwks_transport())
    client = TestClient(app)

    resp = client.get(
        "/v1/me",
        headers={
            "Authorization": f"Bearer {_make_token()}",
            "X-Request-Id": "req_custom_trace_123",
        },
    )
    _assert_error_envelope(resp, status_code=503, code="UNAVAILABLE")
    assert resp.json()["error"]["request_id"] == "req_custom_trace_123"
    assert resp.headers.get("X-Request-Id") == "req_custom_trace_123"

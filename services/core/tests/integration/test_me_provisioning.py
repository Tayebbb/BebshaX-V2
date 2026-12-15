"""PostgreSQL integration tests for GET /v1/me provisioning and profile refresh."""
from __future__ import annotations

import asyncio
import json
import time
from typing import Any

from cryptography.hazmat.primitives.asymmetric import rsa
import httpx
import jwt
from jwt.algorithms import RSAAlgorithm
from sqlalchemy import func, select

from bebshax.api.auth.verifier import FirebaseTokenVerifier
from bebshax.data.models.studies import User, Workspace
from bebshax.obs.health import create_app

_PROJECT_ID = "bebshax-int-proj"
_KID = "int-kid-1"
_PRIVATE_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
_PUBLIC_JWK = {
    **json.loads(RSAAlgorithm.to_jwk(_PRIVATE_KEY.public_key())),
    "kid": _KID,
    "use": "sig",
    "alg": "RS256",
}


def _make_token(
    *,
    sub: str,
    email: str,
    name: str | None = "Ayesha Rahman",
) -> str:
    now = int(time.time())
    payload: dict[str, Any] = {
        "aud": _PROJECT_ID,
        "iss": f"https://securetoken.google.com/{_PROJECT_ID}",
        "sub": sub,
        "email": email,
        "iat": now - 10,
        "exp": now + 3600,
    }
    if name is not None:
        payload["name"] = name
    return jwt.encode(payload, _PRIVATE_KEY, algorithm="RS256", headers={"kid": _KID})


def _test_app(sessions):
    app = create_app()
    app.state.session_factory = sessions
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
    return app


def test_me_provisions_once_and_refreshes_profile(baseline_sessions):
    async def exercise():
        async with baseline_sessions() as sessions:
            app = _test_app(sessions)
            transport = httpx.ASGITransport(app=app)
            async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
                token1 = _make_token(
                    sub="uid-profile-1",
                    email="first@example.com",
                    name="First Name",
                )
                resp1 = await client.get("/v1/me", headers={"Authorization": f"Bearer {token1}"})
                assert resp1.status_code == 200
                body1 = resp1.json()
                assert body1["user"]["id"].startswith("usr_")
                assert body1["user"]["email"] == "first@example.com"
                assert body1["user"]["display_name"] == "First Name"
                assert len(body1["workspaces"]) == 1
                ws1 = body1["workspaces"][0]
                assert ws1["id"].startswith("ws_")
                assert ws1["kind"] == "PERSONAL"
                assert ws1["read_only"] is False

                # Repeat call with updated email and blank display_name
                token2 = _make_token(
                    sub="uid-profile-1",
                    email="updated.founder@example.com",
                    name="   ",
                )
                resp2 = await client.get("/v1/me", headers={"Authorization": f"Bearer {token2}"})
                assert resp2.status_code == 200
                body2 = resp2.json()
                assert body2["user"]["id"] == body1["user"]["id"]
                assert body2["user"]["email"] == "updated.founder@example.com"
                assert body2["user"]["display_name"] == "updated.founder"
                assert body2["workspaces"] == body1["workspaces"]

                # Absent display_name with > 120 char local part
                long_local = "x" * 140
                token3 = _make_token(
                    sub="uid-profile-1",
                    email=f"{long_local}@example.com",
                    name=None,
                )
                resp3 = await client.get("/v1/me", headers={"Authorization": f"Bearer {token3}"})
                assert resp3.status_code == 200
                body3 = resp3.json()
                assert body3["user"]["id"] == body1["user"]["id"]
                assert body3["user"]["display_name"] == "x" * 120
                assert body3["workspaces"][0]["id"] == ws1["id"]

    asyncio.run(exercise())


def test_me_concurrent_first_calls_create_single_user_and_workspace(baseline_sessions):
    async def exercise():
        async with baseline_sessions() as sessions:
            app = _test_app(sessions)
            transport = httpx.ASGITransport(app=app)
            token = _make_token(
                sub="uid-concurrent-1",
                email="concurrent@example.com",
                name="Concurrent User",
            )
            async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
                responses = await asyncio.gather(
                    *[
                        client.get("/v1/me", headers={"Authorization": f"Bearer {token}"})
                        for _ in range(5)
                    ]
                )
            for resp in responses:
                assert resp.status_code == 200

            first_body = responses[0].json()
            for resp in responses[1:]:
                assert resp.json() == first_body

            async with sessions() as verify_session:
                user_count = await verify_session.scalar(
                    select(func.count()).select_from(User).where(User.firebase_uid == "uid-concurrent-1")
                )
                ws_count = await verify_session.scalar(
                    select(func.count())
                    .select_from(Workspace)
                    .where(Workspace.owner_user_id == first_body["user"]["id"])
                )
                assert user_count == 1
                assert ws_count == 1

    asyncio.run(exercise())

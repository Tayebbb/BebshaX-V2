"""PostgreSQL integration tests for DEMO Workspace bootstrap, /v1/me discovery, and access rules."""
from __future__ import annotations

import asyncio
import json
import time
from typing import Annotated

from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi import APIRouter, Depends
import httpx
import jwt
from jwt.algorithms import RSAAlgorithm
from sqlalchemy import func, select

from bebshax.api.auth.verifier import FirebaseTokenVerifier
from bebshax.api.workspaces import (
    WorkspaceAccess,
    bootstrap_demo_workspace,
    ensure_demo_workspace,
    require_resource_access,
    require_workspace_read,
    require_workspace_write,
)
from bebshax.api.workspaces.bootstrap import main as bootstrap_main
from bebshax.data.models.sources import Source, SourceChunk
from bebshax.data.models.studies import Study, User, Workspace
from bebshax.data.repository import WorkspaceRepository
from bebshax.obs.health import create_app

_PROJECT_ID = "bebshax-int-proj"
_KID = "int-kid-2"
_PRIVATE_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
_PUBLIC_JWK = {
    **json.loads(RSAAlgorithm.to_jwk(_PRIVATE_KEY.public_key())),
    "kid": _KID,
    "use": "sig",
    "alg": "RS256",
}


def _make_token(*, sub: str, email: str, name: str = "Founder") -> str:
    now = int(time.time())
    return jwt.encode(
        {
            "aud": _PROJECT_ID,
            "iss": f"https://securetoken.google.com/{_PROJECT_ID}",
            "sub": sub,
            "email": email,
            "name": name,
            "iat": now - 10,
            "exp": now + 3600,
        },
        _PRIVATE_KEY,
        algorithm="RS256",
        headers={"kid": _KID},
    )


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

    probe = APIRouter(prefix="/v1/_probe")

    @probe.get("/workspaces/{ws}/studies")
    async def list_studies(access: Annotated[WorkspaceAccess, Depends(require_workspace_read)]):
        return {"workspace_id": access.workspace_id, "read_only": access.read_only}

    @probe.post("/workspaces/{ws}/studies")
    async def create_study(access: Annotated[WorkspaceAccess, Depends(require_workspace_write)]):
        return {"workspace_id": access.workspace_id}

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
        return {"workspace_id": access.workspace_id, "read_only": access.read_only}

    app.include_router(probe)
    return app


def test_demo_bootstrap_is_idempotent_and_visible_to_all_users(baseline_sessions, monkeypatch):
    async def exercise():
        async with baseline_sessions() as sessions:
            async with sessions() as session:
                async with session.begin():
                    demo1 = await ensure_demo_workspace(session)
            async with sessions() as session:
                async with session.begin():
                    demo2 = await ensure_demo_workspace(session, name="Ignored New Name")

            assert demo1.id.startswith("ws_")
            assert demo2.id == demo1.id
            assert demo2.name == demo1.name

            # Concurrent bootstrap calls preserve the single ownerless DEMO Workspace.
            async def _concurrent_boot():
                async with sessions() as s:
                    async with s.begin():
                        return await ensure_demo_workspace(s)

            concurrent = await asyncio.gather(*[_concurrent_boot() for _ in range(4)])
            assert all(item.id == demo1.id for item in concurrent)

            # CLI bootstrap preserves the same ID as well.
            cli_demo = await bootstrap_demo_workspace()
            assert cli_demo.id == demo1.id
            assert await asyncio.to_thread(bootstrap_main, []) == 0

            async with sessions() as verify_session:
                demo_rows = (
                    await verify_session.execute(select(Workspace).where(Workspace.kind == "DEMO"))
                ).scalars().all()
                assert len(demo_rows) == 1
                assert demo_rows[0].owner_user_id is None

            app = _test_app(sessions)
            transport = httpx.ASGITransport(app=app)
            async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
                r_a = await client.get(
                    "/v1/me",
                    headers={"Authorization": f"Bearer {_make_token(sub='uid-a', email='a@example.com')}"},
                )
                r_b = await client.get(
                    "/v1/me",
                    headers={"Authorization": f"Bearer {_make_token(sub='uid-b', email='b@example.com')}"},
                )

            assert r_a.status_code == 200
            assert r_b.status_code == 200
            ws_a = r_a.json()["workspaces"]
            ws_b = r_b.json()["workspaces"]
            assert [w["kind"] for w in ws_a] == ["PERSONAL", "DEMO"]
            assert [w["kind"] for w in ws_b] == ["PERSONAL", "DEMO"]
            assert ws_a[0]["read_only"] is False
            assert ws_b[0]["read_only"] is False
            assert ws_a[0]["id"] != ws_b[0]["id"]
            assert ws_a[1]["id"] == demo1.id
            assert ws_b[1]["id"] == demo1.id
            assert ws_a[1]["read_only"] is True
            assert ws_b[1]["read_only"] is True

    asyncio.run(exercise())


def test_demo_access_without_user_row_and_workspace_isolation(baseline_sessions):
    async def exercise():
        async with baseline_sessions() as sessions:
            async with sessions() as session:
                async with session.begin():
                    demo = await ensure_demo_workspace(session)
                    demo_repo = WorkspaceRepository(session, demo.id)
                    demo_study = await demo_repo.add(
                        Study,
                        title="Demo Study",
                        decision_question="Should we expand into Dhaka retail kiosks?",
                        market={"age_min": 22, "age_max": 45},
                    )
                    demo_source = await demo_repo.add(
                        Source,
                        study_id=demo_study["id"],
                        kind="FILE",
                        uri="file://demo.txt",
                        title="Demo Source",
                        content_hash="hash-demo-1",
                        status="READY",
                        bytes=10,
                    )
                    demo_chunk = await demo_repo.add(
                        SourceChunk,
                        source_id=demo_source["id"],
                        ordinal=0,
                        text="Demo evidence chunk",
                        char_start=0,
                        char_end=19,
                    )

            app = _test_app(sessions)
            transport = httpx.ASGITransport(app=app)
            token_a = _make_token(sub="uid-user-a", email="a@example.com")
            token_b = _make_token(sub="uid-user-b", email="b@example.com")
            token_unprovisioned = _make_token(sub="uid-first-visitor", email="first@example.com")

            async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
                # 1. Unprovisioned visitor can read DEMO workspace and resources without provisioning.
                resp_demo_ws = await client.get(
                    f"/v1/_probe/workspaces/{demo.id}/studies",
                    headers={"Authorization": f"Bearer {token_unprovisioned}"},
                )
                assert resp_demo_ws.status_code == 200
                assert resp_demo_ws.json() == {"workspace_id": demo.id, "read_only": True}

                resp_demo_chunk = await client.get(
                    f"/v1/_probe/sources/{demo_source['id']}/chunks/{demo_chunk['id']}",
                    headers={"Authorization": f"Bearer {token_unprovisioned}"},
                )
                assert resp_demo_chunk.status_code == 200
                assert resp_demo_chunk.json() == {"workspace_id": demo.id, "read_only": True}

                # Mutations on DEMO return 403 READ_ONLY_WORKSPACE without provisioning.
                resp_demo_post = await client.post(
                    f"/v1/_probe/workspaces/{demo.id}/studies",
                    headers={"Authorization": f"Bearer {token_unprovisioned}"},
                )
                assert resp_demo_post.status_code == 403
                assert resp_demo_post.json()["error"]["code"] == "READ_ONLY_WORKSPACE"

                resp_demo_patch = await client.patch(
                    f"/v1/_probe/studies/{demo_study['id']}",
                    headers={"Authorization": f"Bearer {token_unprovisioned}"},
                )
                assert resp_demo_patch.status_code == 403
                assert resp_demo_patch.json()["error"]["code"] == "READ_ONLY_WORKSPACE"

                async with sessions() as verify_session:
                    visitor_count = await verify_session.scalar(
                        select(func.count()).select_from(User).where(User.firebase_uid == "uid-first-visitor")
                    )
                    assert visitor_count == 0

                # 2. Provision User A and User B via /v1/me, then seed resources in User B's workspace.
                me_a = (await client.get("/v1/me", headers={"Authorization": f"Bearer {token_a}"})).json()
                me_b = (await client.get("/v1/me", headers={"Authorization": f"Bearer {token_b}"})).json()
                ws_a_id = me_a["workspaces"][0]["id"]
                ws_b_id = me_b["workspaces"][0]["id"]

                async with sessions() as session:
                    async with session.begin():
                        repo_b = WorkspaceRepository(session, ws_b_id)
                        study_b = await repo_b.add(
                            Study,
                            title="User B Study",
                            decision_question="Should User B launch a subscription tier?",
                            market={"age_min": 20, "age_max": 40},
                        )
                        src_b1 = await repo_b.add(
                            Source,
                            study_id=study_b["id"],
                            kind="FILE",
                            uri="file://b1.txt",
                            title="B1",
                            content_hash="hash-b-1",
                            status="READY",
                            bytes=5,
                        )
                        src_b2 = await repo_b.add(
                            Source,
                            study_id=study_b["id"],
                            kind="FILE",
                            uri="file://b2.txt",
                            title="B2",
                            content_hash="hash-b-2",
                            status="READY",
                            bytes=5,
                        )
                        chunk_b1 = await repo_b.add(
                            SourceChunk,
                            source_id=src_b1["id"],
                            ordinal=0,
                            text="B1 chunk",
                            char_start=0,
                            char_end=8,
                        )

                # User A can access own personal workspace.
                own_write = await client.post(
                    f"/v1/_probe/workspaces/{ws_a_id}/studies",
                    headers={"Authorization": f"Bearer {token_a}"},
                )
                assert own_write.status_code == 200
                assert own_write.json() == {"workspace_id": ws_a_id}

                # User B can access own chunk when source_id matches, but gets 404 for sibling source_id.
                own_chunk = await client.get(
                    f"/v1/_probe/sources/{src_b1['id']}/chunks/{chunk_b1['id']}",
                    headers={"Authorization": f"Bearer {token_b}"},
                )
                assert own_chunk.status_code == 200

                mismatched_chunk = await client.get(
                    f"/v1/_probe/sources/{src_b2['id']}/chunks/{chunk_b1['id']}",
                    headers={"Authorization": f"Bearer {token_b}"},
                )
                foreign_ws = await client.get(
                    f"/v1/_probe/workspaces/{ws_b_id}/studies",
                    headers={"Authorization": f"Bearer {token_a}"},
                )
                missing_ws = await client.get(
                    "/v1/_probe/workspaces/ws_does_not_exist/studies",
                    headers={"Authorization": f"Bearer {token_a}"},
                )
                foreign_study = await client.patch(
                    f"/v1/_probe/studies/{study_b['id']}",
                    headers={"Authorization": f"Bearer {token_a}"},
                )
                missing_study = await client.patch(
                    "/v1/_probe/studies/std_does_not_exist",
                    headers={"Authorization": f"Bearer {token_a}"},
                )

                for resp in (mismatched_chunk, foreign_ws, missing_ws, foreign_study, missing_study):
                    assert resp.status_code == 404
                    err = resp.json()["error"]
                    assert err["code"] == "NOT_FOUND"
                    assert err["message"] == "Resource not found."
                    assert err["details"] == []
                    assert err["retry_after_s"] is None

    asyncio.run(exercise())

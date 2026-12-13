"""Unit tests for GET /v1/runs/{id}/events resumable SSE stream (Ticket 06)."""
from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import time
from typing import Any

from cryptography.hazmat.primitives.asymmetric import rsa
import httpx
import jsonschema
import jwt
from jwt.algorithms import RSAAlgorithm
import pytest
from sqlalchemy.sql.selectable import Select

from bebshax.api.auth.verifier import FirebaseTokenVerifier
from bebshax.api.db import get_db_session
from bebshax.obs.health import create_app

_EVENTS_SCHEMA = json.loads(
    (Path(__file__).resolve().parents[5] / "contracts/events.schema.json").read_text()
)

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


class _FakeResult:
    def __init__(self, rows: list[dict[str, Any]]) -> None:
        self._rows = rows

    def mappings(self) -> _FakeMappings:
        return _FakeMappings(self._rows)

    def scalar_one_or_none(self) -> Any:
        if not self._rows:
            return None
        return next(iter(self._rows[0].values()))


class _InMemorySseSession:
    def __init__(self) -> None:
        now = datetime(2026, 12, 13, 12, 0, 0, tzinfo=timezone.utc)
        self.users = [
            {"id": "usr_owner", "firebase_uid": "uid-owner"},
            {"id": "usr_other", "firebase_uid": "uid-other"},
        ]
        self.workspaces = [
            {"id": "ws_owner", "owner_user_id": "usr_owner", "kind": "PERSONAL"},
            {"id": "ws_other", "owner_user_id": "usr_other", "kind": "PERSONAL"},
        ]
        self.runs: dict[str, dict[str, Any]] = {
            "run_01OWN0000000000000000001": {
                "id": "run_01OWN0000000000000000001",
                "workspace_id": "ws_owner",
                "study_id": "std_01",
                "mode": "FAKE",
                "status": "PUBLISHED",
                "event_seq": 2,
            },
            "run_01OTH0000000000000000001": {
                "id": "run_01OTH0000000000000000001",
                "workspace_id": "ws_other",
                "study_id": "std_02",
                "mode": "FAKE",
                "status": "PUBLISHED",
                "event_seq": 1,
            },
        }
        self.events: list[dict[str, Any]] = [
            {
                "workspace_id": "ws_owner",
                "run_id": "run_01OWN0000000000000000001",
                "seq": 1,
                "schema_version": 1,
                "ts": now,
                "mode": "FAKE",
                "type": "run.status_changed",
                "node": None,
                "payload": {"from": None, "to": "PLANNING"},
            },
            {
                "workspace_id": "ws_owner",
                "run_id": "run_01OWN0000000000000000001",
                "seq": 2,
                "schema_version": 1,
                "ts": now + timedelta(seconds=1),
                "mode": "FAKE",
                "type": "run.completed",
                "node": None,
                "payload": {"status": "PUBLISHED"},
            },
        ]

    async def execute(self, stmt: Any) -> _FakeResult:
        if not isinstance(stmt, Select):
            raise AssertionError(f"Unexpected statement: {stmt}")
        compiled = stmt.compile()
        sql = str(compiled)
        params = dict(compiled.params)

        if 'FROM "user"' in sql or "FROM user" in sql:
            uid = next(iter(params.values()))
            rows = [u for u in self.users if u["firebase_uid"] == uid]
            return _FakeResult([{"id": rows[0]["id"]}] if rows else [])

        if "FROM workspace" in sql:
            owner_id = params.get("owner_user_id_1")
            kind = params.get("kind_1")
            if owner_id is not None:
                rows = [w for w in self.workspaces if w["owner_user_id"] == owner_id]
                return _FakeResult(rows)
            if kind is not None:
                rows = [w for w in self.workspaces if w["kind"] == kind]
                return _FakeResult(rows)

        if "FROM run_event" in sql:
            run_id = params["run_id_1"]
            ws_id = params["workspace_id_1"]
            after_seq = params["seq_1"]
            limit = int(params.get("param_1", 200))
            matched = [
                e
                for e in self.events
                if e["run_id"] == run_id and e["workspace_id"] == ws_id and e["seq"] > after_seq
            ]
            matched.sort(key=lambda e: e["seq"])
            return _FakeResult(matched[:limit])

        if "FROM run" in sql:
            run_id = params["id_1"]
            run = self.runs.get(run_id)
            if run is None:
                return _FakeResult([])
            ws_id = params.get("workspace_id_1")
            if ws_id is not None and run["workspace_id"] != ws_id:
                return _FakeResult([])
            row = dict(run)
            if "JOIN workspace" in sql:
                ws = next(w for w in self.workspaces if w["id"] == run["workspace_id"])
                uid = params.get("firebase_uid_1")
                caller = next((u for u in self.users if u["firebase_uid"] == uid), None)
                if ws["kind"] != "DEMO" and (caller is None or ws["owner_user_id"] != caller["id"]):
                    return _FakeResult([])
                row["kind"] = ws["kind"]
                row["owner_user_id"] = ws["owner_user_id"]
                row["user_id"] = caller["id"] if caller else ws["owner_user_id"]
            return _FakeResult([row])

        raise AssertionError(f"Unexpected SELECT SQL: {sql} params={params}")


def _make_app(session: _InMemorySseSession, *, heartbeat_s: float = 15.0, poll_s: float = 0.01):
    app = create_app()
    app.state.token_verifier = FirebaseTokenVerifier(
        _PROJECT_ID,
        transport=httpx.MockTransport(
            lambda request: httpx.Response(200, json={"keys": [_PUBLIC_JWK]})
        ),
    )
    app.state.sse_heartbeat_interval_s = heartbeat_s
    app.state.sse_poll_interval_s = poll_s

    async def _override_session():
        yield session

    app.dependency_overrides[get_db_session] = _override_session
    return app


def _parse_sse_frames(raw_text: str) -> list[dict[str, Any]]:
    """Parse SSE text into event dicts and heartbeat markers."""
    frames: list[dict[str, Any]] = []
    for block in raw_text.split("\n\n"):
        if not block.strip():
            continue
        if block.strip() == ": hb":
            frames.append({"comment": "hb"})
            continue
        event: dict[str, Any] = {}
        for line in block.splitlines():
            if line.startswith("id: "):
                event["id"] = line[4:]
            elif line.startswith("event: "):
                event["event"] = line[7:]
            elif line.startswith("data: "):
                event["data"] = json.loads(line[6:])
        frames.append(event)
    return frames


@pytest.mark.asyncio
async def test_sse_returns_404_for_missing_or_other_workspace_before_cursor_validation() -> None:
    session = _InMemorySseSession()
    app = _make_app(session)
    transport = httpx.ASGITransport(app=app)
    headers = {"Authorization": f"Bearer {_make_token()}"}

    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        unauth = await client.get("/v1/runs/run_01OWN0000000000000000001/events")
        assert unauth.status_code == 401

        missing = await client.get(
            "/v1/runs/run_missing/events?after_seq=not-an-int",
            headers=headers,
        )
        assert missing.status_code == 404
        assert missing.json()["error"]["code"] == "NOT_FOUND"

        other_ws = await client.get(
            "/v1/runs/run_01OTH0000000000000000001/events",
            headers={**headers, "Last-Event-ID": "bad-cursor"},
        )
        assert other_ws.status_code == 404
        assert other_ws.json()["error"]["code"] == "NOT_FOUND"


@pytest.mark.asyncio
async def test_sse_streams_saved_c02_events_and_closes_on_terminal_run() -> None:
    session = _InMemorySseSession()
    app = _make_app(session)
    transport = httpx.ASGITransport(app=app)
    headers = {"Authorization": f"Bearer {_make_token()}"}

    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.get(
            "/v1/runs/run_01OWN0000000000000000001/events",
            headers=headers,
        )
        assert resp.status_code == 200
        assert resp.headers["content-type"].startswith("text/event-stream")

        frames = _parse_sse_frames(resp.text)
        assert len(frames) == 2
        assert frames[0]["id"] == "run_01OWN0000000000000000001:1"
        assert frames[0]["event"] == "run.status_changed"
        assert frames[1]["id"] == "run_01OWN0000000000000000001:2"
        assert frames[1]["event"] == "run.completed"
        for frame in frames:
            jsonschema.validate(frame["data"], _EVENTS_SCHEMA)


@pytest.mark.asyncio
async def test_sse_cursor_precedence_and_resume_strictly_after_cursor() -> None:
    session = _InMemorySseSession()
    app = _make_app(session)
    transport = httpx.ASGITransport(app=app)
    headers = {"Authorization": f"Bearer {_make_token()}"}

    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        # after_seq=1 resumes strictly after seq=1 -> only seq=2
        resp_after = await client.get(
            "/v1/runs/run_01OWN0000000000000000001/events?after_seq=1",
            headers=headers,
        )
        assert resp_after.status_code == 200
        frames_after = _parse_sse_frames(resp_after.text)
        assert [f["id"] for f in frames_after] == ["run_01OWN0000000000000000001:2"]

        # Last-Event-ID takes precedence over after_seq=0
        resp_leid = await client.get(
            "/v1/runs/run_01OWN0000000000000000001/events?after_seq=0",
            headers={**headers, "Last-Event-ID": "run_01OWN0000000000000000001:1"},
        )
        assert resp_leid.status_code == 200
        frames_leid = _parse_sse_frames(resp_leid.text)
        assert [f["id"] for f in frames_leid] == ["run_01OWN0000000000000000001:2"]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("query", "last_event_id", "expected_issue"),
    [
        ("?after_seq=-1", None, "cursor_invalid"),
        ("?after_seq=abc", None, "cursor_invalid"),
        ("?after_seq=", None, "cursor_invalid"),
        ("?after_seq=3", None, "cursor_ahead_of_tail"),
        ("", "", "cursor_invalid"),
        ("", "bad-cursor", "cursor_invalid"),
        ("", "run_01OWN0000000000000000001:0", "cursor_invalid"),
        ("", "run_01OWN0000000000000000001:-1", "cursor_invalid"),
        ("", "run_01OWN0000000000000000001:abc", "cursor_invalid"),
        ("", "run_01OWN0000000000000000001:1:2", "cursor_invalid"),
        ("", "run_01OTHER00000000000000001:1", "cursor_mismatch"),
        ("", "run_01OWN0000000000000000001:3", "cursor_ahead_of_tail"),
    ],
)
async def test_sse_rejects_invalid_wrong_run_and_ahead_of_tail_cursors_with_400(
    query: str,
    last_event_id: str | None,
    expected_issue: str,
) -> None:
    session = _InMemorySseSession()
    app = _make_app(session)
    transport = httpx.ASGITransport(app=app)
    headers = {"Authorization": f"Bearer {_make_token()}"}
    if last_event_id is not None:
        headers["Last-Event-ID"] = last_event_id

    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.get(
            f"/v1/runs/run_01OWN0000000000000000001/events{query}",
            headers=headers,
        )
        assert resp.status_code == 400
        body = resp.json()
        assert body["error"]["code"] == "VALIDATION_FAILED"
        assert body["error"]["details"][0]["issue"] == expected_issue


def _add_event(
    session: _InMemorySseSession,
    *,
    run_id: str,
    seq: int,
    type_: str,
    node: str | None,
    payload: dict[str, Any],
    terminal_status: str | None = None,
) -> None:
    session.events.append(
        {
            "workspace_id": "ws_owner",
            "run_id": run_id,
            "seq": seq,
            "schema_version": 1,
            "ts": datetime(2026, 12, 13, 12, 0, seq, tzinfo=timezone.utc),
            "mode": "FAKE",
            "type": type_,
            "node": node,
            "payload": payload,
        }
    )
    session.runs[run_id]["event_seq"] = seq
    if terminal_status is not None:
        session.runs[run_id]["status"] = terminal_status


@pytest.mark.asyncio
async def test_sse_bridges_catchup_and_live_commits_without_gaps_or_duplicates() -> None:
    session = _InMemorySseSession()
    run_id = "run_01OWN0000000000000000001"
    session.runs[run_id]["status"] = "PLANNING"
    session.runs[run_id]["event_seq"] = 2
    session.events[1] = {
        "workspace_id": "ws_owner",
        "run_id": run_id,
        "seq": 2,
        "schema_version": 1,
        "ts": datetime(2026, 12, 13, 12, 0, 2, tzinfo=timezone.utc),
        "mode": "FAKE",
        "type": "node.started",
        "node": "planner",
        "payload": {"node": "planner"},
    }

    app = _make_app(session, heartbeat_s=5.0, poll_s=0.01)
    transport = httpx.ASGITransport(app=app)
    headers = {"Authorization": f"Bearer {_make_token()}"}

    async def _commit_remaining_events() -> None:
        await asyncio.sleep(0.03)
        _add_event(
            session,
            run_id=run_id,
            seq=3,
            type_="plan.ready",
            node="planner",
            payload={"plan_version": 1, "estimate": {"calls": 10, "tokens": 1000}},
        )
        await asyncio.sleep(0.03)
        _add_event(
            session,
            run_id=run_id,
            seq=4,
            type_="run.status_changed",
            node=None,
            payload={"from": "PLANNING", "to": "PUBLISHED"},
        )
        _add_event(
            session,
            run_id=run_id,
            seq=5,
            type_="run.completed",
            node=None,
            payload={"status": "PUBLISHED"},
            terminal_status="PUBLISHED",
        )

    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        writer_task = asyncio.create_task(_commit_remaining_events())
        async with client.stream("GET", f"/v1/runs/{run_id}/events", headers=headers) as resp:
            assert resp.status_code == 200
            raw = (await resp.aread()).decode("utf-8")
        await writer_task

    frames = _parse_sse_frames(raw)
    seqs = [f["data"]["seq"] for f in frames if "data" in f]
    assert seqs == [1, 2, 3, 4, 5]
    for f in frames:
        if "data" in f:
            jsonschema.validate(f["data"], _EVENTS_SCHEMA)


@pytest.mark.asyncio
async def test_sse_emits_heartbeats_during_quiet_wait_and_cleans_up_on_disconnect() -> None:
    session = _InMemorySseSession()
    run_id = "run_01OWN0000000000000000001"
    session.runs[run_id]["status"] = "AWAITING_APPROVAL"
    session.runs[run_id]["event_seq"] = 1
    session.events = session.events[:1]

    closed_runs: list[str] = []
    app = _make_app(session, heartbeat_s=0.03, poll_s=0.01)
    app.state.on_sse_stream_closed = closed_runs.append

    receive_queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue()
    send_queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue()
    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": "GET",
        "scheme": "http",
        "path": f"/v1/runs/{run_id}/events",
        "raw_path": f"/v1/runs/{run_id}/events".encode("ascii"),
        "query_string": b"",
        "headers": [(b"authorization", f"Bearer {_make_token()}".encode("ascii"))],
        "client": ("127.0.0.1", 12345),
        "server": ("test", 80),
    }

    app_task = asyncio.create_task(app(scope, receive_queue.get, send_queue.put))
    chunks: list[str] = []
    hb_count = 0
    try:
        while hb_count < 2:
            msg = await asyncio.wait_for(send_queue.get(), timeout=2.0)
            if msg["type"] == "http.response.start":
                assert msg["status"] == 200
            elif msg["type"] == "http.response.body":
                text = msg.get("body", b"").decode("utf-8")
                if text:
                    chunks.append(text)
                    hb_count += text.count(": hb\n\n")
        await receive_queue.put({"type": "http.disconnect"})
        await asyncio.wait_for(app_task, timeout=2.0)
    finally:
        if not app_task.done():
            app_task.cancel()

    assert hb_count >= 2
    assert closed_runs == [run_id]


@pytest.mark.asyncio
async def test_sse_reconnect_from_final_event_closes_promptly() -> None:
    session = _InMemorySseSession()
    run_id = "run_01OWN0000000000000000001"
    app = _make_app(session, heartbeat_s=0.05, poll_s=0.01)
    transport = httpx.ASGITransport(app=app)
    headers = {"Authorization": f"Bearer {_make_token()}"}

    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        resp_leid = await asyncio.wait_for(
            client.get(
                f"/v1/runs/{run_id}/events",
                headers={**headers, "Last-Event-ID": f"{run_id}:2"},
            ),
            timeout=1.0,
        )
        assert resp_leid.status_code == 200
        assert resp_leid.text == ""

        resp_after = await asyncio.wait_for(
            client.get(f"/v1/runs/{run_id}/events?after_seq=2", headers=headers),
            timeout=1.0,
        )
        assert resp_after.status_code == 200
        assert resp_after.text == ""


@pytest.mark.asyncio
async def test_sse_uses_session_factory_for_polling_when_configured() -> None:
    session = _InMemorySseSession()
    run_id = "run_01OWN0000000000000000001"
    app = _make_app(session, heartbeat_s=5.0, poll_s=0.01)

    class _SessionCtx:
        async def __aenter__(self) -> _InMemorySseSession:
            return session

        async def __aexit__(self, exc_type, exc, tb) -> None:
            return None

    poll_calls = 0

    def _factory() -> _SessionCtx:
        nonlocal poll_calls
        poll_calls += 1
        return _SessionCtx()

    app.state.session_factory = _factory
    transport = httpx.ASGITransport(app=app)
    headers = {"Authorization": f"Bearer {_make_token()}"}

    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.get(f"/v1/runs/{run_id}/events", headers=headers)
        assert resp.status_code == 200
        frames = _parse_sse_frames(resp.text)
        assert [f["data"]["seq"] for f in frames] == [1, 2]
        assert poll_calls >= 1


@pytest.mark.asyncio
async def test_sse_expired_recording_returns_410_before_opening_stream() -> None:
    session = _InMemorySseSession()
    run_id = "run_01OWN0000000000000000001"
    session.runs[run_id]["recording_expired_at"] = datetime(2026, 12, 2, 12, 0, 0, tzinfo=timezone.utc)
    session.events = [e for e in session.events if e["run_id"] != run_id]

    app = _make_app(session, heartbeat_s=0.05, poll_s=0.01)
    transport = httpx.ASGITransport(app=app)
    headers = {"Authorization": f"Bearer {_make_token()}"}

    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        resp_root = await client.get(f"/v1/runs/{run_id}/events", headers=headers)
        assert resp_root.status_code == 410
        assert resp_root.json()["error"]["code"] == "RECORDING_EXPIRED"

        resp_mid = await client.get(f"/v1/runs/{run_id}/events?after_seq=1", headers=headers)
        assert resp_mid.status_code == 410
        assert resp_mid.json()["error"]["code"] == "RECORDING_EXPIRED"

        resp_leid = await client.get(
            f"/v1/runs/{run_id}/events",
            headers={**headers, "Last-Event-ID": f"{run_id}:1"},
        )
        assert resp_leid.status_code == 410
        assert resp_leid.json()["error"]["code"] == "RECORDING_EXPIRED"

        # Reconnecting at the final seq does not need expired history -> closes promptly
        resp_tail = await asyncio.wait_for(
            client.get(f"/v1/runs/{run_id}/events?after_seq=2", headers=headers),
            timeout=1.0,
        )
        assert resp_tail.status_code == 200
        assert resp_tail.text == ""


@pytest.mark.asyncio
async def test_sse_closes_if_retention_expires_after_cursor_validation(monkeypatch) -> None:
    from bebshax.api.runs import events as sse

    session = _InMemorySseSession()
    app = _make_app(session)
    transport = httpx.ASGITransport(app=app)
    headers = {"Authorization": f"Bearer {_make_token()}"}
    run_id = "run_01OWN0000000000000000001"

    async def expired_during_poll(**kwargs):
        return {"status": "PUBLISHED", "event_seq": 2, "recording_expired_at": datetime.now(timezone.utc)}, []

    monkeypatch.setattr(sse, "_poll_once", expired_during_poll)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        response = await asyncio.wait_for(client.get(f"/v1/runs/{run_id}/events", headers=headers), timeout=1)
    assert response.status_code == 200
    assert response.text == ""

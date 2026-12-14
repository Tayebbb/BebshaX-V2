"""Unit tests for Replay SSE pacing and speed handling (Ticket 07)."""
from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone
import json
import time
from typing import Any

from cryptography.hazmat.primitives.asymmetric import rsa
import httpx
import jwt
from jwt.algorithms import RSAAlgorithm
import pytest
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

    def one_or_none(self) -> dict[str, Any] | None:
        return self._rows[0] if self._rows else None

    def all(self) -> list[dict[str, Any]]:
        return list(self._rows)


class _FakeResult:
    def __init__(self, rows: list[dict[str, Any]]) -> None:
        self._rows = rows

    def mappings(self) -> _FakeMappings:
        return _FakeMappings(self._rows)


class _ReplaySseSession:
    def __init__(self) -> None:
        t0 = datetime(2026, 12, 13, 12, 0, 0, tzinfo=timezone.utc)
        self.users = [{"id": "usr_owner", "firebase_uid": "uid-owner"}]
        self.workspaces = [{"id": "ws_owner", "owner_user_id": "usr_owner", "kind": "PERSONAL"}]
        self.runs: dict[str, dict[str, Any]] = {
            "run_01FAKE000000000000000001": {
                "id": "run_01FAKE000000000000000001",
                "workspace_id": "ws_owner",
                "study_id": "std_01",
                "mode": "FAKE",
                "status": "PUBLISHED",
                "event_seq": 2,
            },
            "run_01RPL0000000000000000001": {
                "id": "run_01RPL0000000000000000001",
                "workspace_id": "ws_owner",
                "study_id": "std_01",
                "mode": "REPLAY",
                "status": "PUBLISHED",
                "event_seq": 3,
            },
        }
        self.events: list[dict[str, Any]] = [
            {
                "workspace_id": "ws_owner",
                "run_id": "run_01FAKE000000000000000001",
                "seq": 1,
                "schema_version": 1,
                "ts": t0,
                "mode": "FAKE",
                "type": "run.status_changed",
                "node": None,
                "payload": {"from": "PLANNING", "to": "RUNNING"},
            },
            {
                "workspace_id": "ws_owner",
                "run_id": "run_01FAKE000000000000000001",
                "seq": 2,
                "schema_version": 1,
                "ts": t0 + timedelta(seconds=10),
                "mode": "FAKE",
                "type": "run.completed",
                "node": None,
                "payload": {"status": "PUBLISHED"},
            },
            {
                "workspace_id": "ws_owner",
                "run_id": "run_01RPL0000000000000000001",
                "seq": 1,
                "schema_version": 1,
                "ts": t0,
                "mode": "REPLAY",
                "type": "run.status_changed",
                "node": None,
                "payload": {"from": "PLANNING", "to": "RUNNING"},
            },
            {
                "workspace_id": "ws_owner",
                "run_id": "run_01RPL0000000000000000001",
                "seq": 2,
                "schema_version": 1,
                "ts": t0 + timedelta(milliseconds=80),
                "mode": "REPLAY",
                "type": "node.started",
                "node": "guard",
                "payload": {},
            },
            {
                "workspace_id": "ws_owner",
                "run_id": "run_01RPL0000000000000000001",
                "seq": 3,
                "schema_version": 1,
                "ts": t0 + timedelta(milliseconds=240),
                "mode": "REPLAY",
                "type": "run.completed",
                "node": None,
                "payload": {"status": "PUBLISHED"},
            },
        ]

    async def execute(self, stmt: Any) -> _FakeResult:
        assert isinstance(stmt, Select)
        compiled = stmt.compile()
        sql = str(compiled)
        params = dict(compiled.params)

        if 'FROM "user"' in sql or "FROM user" in sql:
            uid = next(iter(params.values()))
            rows = [u for u in self.users if u["firebase_uid"] == uid]
            return _FakeResult([{"id": rows[0]["id"]}] if rows else [])

        if "FROM workspace" in sql:
            owner_id = params.get("owner_user_id_1")
            if owner_id is not None:
                return _FakeResult([w for w in self.workspaces if w["owner_user_id"] == owner_id])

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
                if caller is None or ws["owner_user_id"] != caller["id"]:
                    return _FakeResult([])
                row["kind"] = ws["kind"]
                row["owner_user_id"] = ws["owner_user_id"]
                row["user_id"] = caller["id"]
            return _FakeResult([row])

        return _FakeResult([])


def _make_app(session: _ReplaySseSession, *, heartbeat_s: float = 15.0, poll_s: float = 0.01):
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
async def test_sse_rejects_invalid_speed_and_ignores_speed_for_non_replay() -> None:
    session = _ReplaySseSession()
    app = _make_app(session)
    headers = {"Authorization": f"Bearer {_make_token()}"}

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://testserver",
    ) as client:
        for bad in ("0", "-1.5", "fast", "nan", "inf"):
            resp = await client.get(
                f"/v1/runs/run_01RPL0000000000000000001/events?speed={bad}",
                headers=headers,
            )
            assert resp.status_code == 400, f"expected 400 for speed={bad}, got {resp.status_code}"
            assert resp.json()["error"]["code"] == "VALIDATION_FAILED"

        # Non-REPLAY run with 10s gap and speed=0.01 must NOT pace (finishes immediately)
        t_start = time.monotonic()
        non_replay = await client.get(
            "/v1/runs/run_01FAKE000000000000000001/events?speed=0.01",
            headers=headers,
        )
        elapsed = time.monotonic() - t_start
        assert non_replay.status_code == 200
        assert elapsed < 0.5
        frames = _parse_sse_frames(non_replay.text)
        assert [f["data"]["seq"] for f in frames] == [1, 2]


@pytest.mark.asyncio
async def test_sse_replay_independent_viewer_speeds_heartbeats_and_reconnect() -> None:
    session = _ReplaySseSession()
    # Short heartbeat (30ms) so the 160ms gap at speed=1.0 emits heartbeats
    app = _make_app(session, heartbeat_s=0.03, poll_s=0.005)
    headers = {"Authorization": f"Bearer {_make_token()}"}

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://testserver",
    ) as client:
        async def _watch(speed: float, extra_params: str = "") -> tuple[float, list[dict[str, Any]]]:
            t0 = time.monotonic()
            resp = await client.get(
                f"/v1/runs/run_01RPL0000000000000000001/events?speed={speed}{extra_params}",
                headers=headers,
            )
            dt = time.monotonic() - t0
            assert resp.status_code == 200
            return dt, _parse_sse_frames(resp.text)

        (fast_dt, fast_frames), (slow_dt, slow_frames) = await asyncio.gather(
            _watch(10.0),   # 240ms / 10 = 24ms
            _watch(1.0),    # 240ms / 1 = 240ms (with 30ms heartbeats during 160ms gap)
        )

        fast_events = [f for f in fast_frames if "data" in f]
        slow_events = [f for f in slow_frames if "data" in f]
        slow_hbs = [f for f in slow_frames if f.get("comment") == "hb"]

        assert [e["data"]["seq"] for e in fast_events] == [1, 2, 3]
        assert [e["data"]["seq"] for e in slow_events] == [1, 2, 3]
        assert fast_dt < 0.12
        assert slow_dt >= 0.20
        assert len(slow_hbs) >= 2

        # Reconnect from seq 1 at speed=2.0 -> paces remaining gap (240-80 = 160ms / 2 = 80ms)
        t_rec = time.monotonic()
        rec_resp = await client.get(
            "/v1/runs/run_01RPL0000000000000000001/events?speed=2.0",
            headers={**headers, "Last-Event-ID": "run_01RPL0000000000000000001:1"},
        )
        rec_dt = time.monotonic() - t_rec
        assert rec_resp.status_code == 200
        rec_events = [f for f in _parse_sse_frames(rec_resp.text) if "data" in f]
        assert [e["data"]["seq"] for e in rec_events] == [2, 3]
        assert 0.06 <= rec_dt < 0.18
